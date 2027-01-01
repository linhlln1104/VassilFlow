"""Post-write source check and run verification evidence.

After a successful ``write_file`` or ``str_replace``, the middleware reads the
file back through the sandbox and checks its syntax: Python with ``ast``, JSON
with ``json``, and JavaScript with ``node --check`` when Node.js is on the
Gateway host. ``node --check`` parses the file and runs no code. A failing
check is appended to the tool result, so the model sees the error next to the
write that caused it; the file stays written, because rejecting a large write
would make the model generate it again.

With ``api_contract`` on, the API calls in a written frontend file are compared
with the routes that the FastAPI source of the same project declares
(``vassilflow.utils.api_contract``). Only certain mismatches are reported.

The middleware also records, in ``runtime.context``, which files the run wrote,
the latest check of each file and the outcome of every test run (a configured
test tool or a test command through ``bash``). The worker turns that record
into the run's verification verdict, see ``vassilflow.runtime.runs.verification``.

It uses only ``wrap_tool_call`` / ``awrap_tool_call``, so it adds no graph step.
"""

from __future__ import annotations

import ast
import asyncio
import json
import logging
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, override

from langchain.agents.middleware import AgentMiddleware
from langchain.agents.middleware.types import ToolCallRequest
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from vassilflow.agents.middlewares.tool_result_meta import TOOL_META_KEY
from vassilflow.config.write_check_config import DEFAULT_TEST_TOOLS, WriteCheckConfig
from vassilflow.runtime.runs.verification import RUN_EVIDENCE_CONTEXT_KEY, new_evidence
from vassilflow.utils.api_contract import FRONTEND_SUFFIXES, RouteTable, api_calls, compare, describe_mismatch

logger = logging.getLogger(__name__)

WRITE_CHECK_KEY = "write_check"
WRITE_TOOLS = frozenset({"write_file", "str_replace"})
_JS_SUFFIXES = (".js", ".mjs", ".cjs")
_MAX_TESTS = 50
_MAX_SAVED = 200
_MAX_ERROR_CHARS = 300
_ESM_RE = re.compile(r"^\s*(?:import\s*[\w{*'\"(]|export\s)", re.MULTILINE)
_NODE_LOCATION_RE = re.compile(r":(\d+)\s*$")
_HTML_SUFFIXES = (".html", ".htm")
_MAX_REFERENCES = 50
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_HTML_REFERENCE_RE = re.compile(
    r"<(?:script|img|source|iframe|audio|video)\b[^>]*?\bsrc\s*=\s*(?P<q1>[\"'])(?P<src>[^\"']+)(?P=q1)"
    r"|<link\b[^>]*?\bhref\s*=\s*(?P<q2>[\"'])(?P<href>[^\"']+)(?P=q2)",
    re.IGNORECASE,
)
# Relative ES module specifiers; bare specifiers resolve through a package map.
_JS_IMPORT_RE = re.compile(
    r"""(?:\bfrom\s*|^\s*import\s*|\bimport\(\s*)(?P<q>["'])(?P<spec>\.{1,2}/[^"'\n]+)(?P=q)""",
    re.MULTILINE,
)
_URL_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_TEMPLATE_MARKERS = ("{{", "${", "<%", "{%")
_THREAD_AREA_RE = re.compile(r"(?P<area>/mnt/user-data/(?:workspace|outputs))/(?:(?P<project>[^/]+)/)?")
_MAX_API_MISMATCHES = 20
# A bash command counts as a test run only when one of its executables is a test runner.
_TEST_COMMAND_RE = re.compile(
    r"(?:^|[;&|(]\s*|\s)(?:pytest|py\.test|tox|nox|vitest|jest|mocha|phpunit|rspec|"
    r"python3?\s+-m\s+(?:pytest|unittest)|node\s+--test|"
    r"(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?test|go\s+test|cargo\s+test|dotnet\s+test|"
    r"mvn\s+(?:\S+\s+)*test|gradle\w*\s+(?:\S+\s+)*test|make\s+test)\b"
)

_node_lock = threading.Lock()
_node_path: str | None | bool = False  # False: not looked up yet


def _node_binary() -> str | None:
    global _node_path
    with _node_lock:
        if _node_path is False:
            _node_path = shutil.which("node")
        return _node_path or None


def _bounded(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= _MAX_ERROR_CHARS else text[: _MAX_ERROR_CHARS - 1] + "…"


def _node_error(stderr: str) -> str:
    lines = [line.rstrip() for line in stderr.splitlines()]
    location = None
    if lines:
        match = _NODE_LOCATION_RE.search(lines[0])
        location = match.group(1) if match else None
    message = next((line.strip() for line in lines if re.match(r"\s*\w*Error\b", line)), "")
    if not message:
        message = next((line.strip() for line in lines if line.strip()), "node --check failed")
    return _bounded(f"line {location}: {message}" if location else message)


def check_javascript(content: str, suffix: str, *, timeout: float) -> tuple[bool | None, str | None]:
    """Parse JavaScript with ``node --check``; ``(None, reason)`` when it cannot run."""
    node = _node_binary()
    if node is None:
        return None, "node_unavailable"
    if suffix == ".js" and _ESM_RE.search(content):
        suffix = ".mjs"
    env = {key: value for key, value in os.environ.items() if key not in ("NODE_OPTIONS", "NODE_PATH")}
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    with tempfile.TemporaryDirectory(prefix="vf-write-check-") as directory:
        target = Path(directory) / f"source{suffix}"
        target.write_text(content, encoding="utf-8")
        try:
            completed = subprocess.run(  # noqa: S603 - fixed argv, parse only
                [node, "--check", str(target)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                env=env,
                stdin=subprocess.DEVNULL,
                creationflags=flags,
            )
        except subprocess.TimeoutExpired:
            return None, "timeout"
        except OSError as exc:
            return None, f"node_failed:{type(exc).__name__}"
    if completed.returncode == 0:
        return True, None
    return False, _node_error(completed.stderr.replace(str(target), "source"))


def check_source(path: str, content: str, config: WriteCheckConfig) -> tuple[bool | None, str | None, str | None]:
    """Return ``(ok, error, checker)``; ``ok`` is None when the file was not checked."""
    lower = path.lower()
    if len(content.encode("utf-8", errors="replace")) > config.max_file_bytes:
        return None, "too_large", None
    if lower.endswith(".py"):
        try:
            ast.parse(content, filename=path)
        except SyntaxError as exc:
            return False, _bounded(f"line {exc.lineno}: SyntaxError: {exc.msg}"), "python"
        except ValueError as exc:
            return False, _bounded(f"ValueError: {exc}"), "python"
        return True, None, "python"
    if lower.endswith(".json"):
        try:
            json.loads(content)
        except ValueError as exc:
            return False, _bounded(f"JSONDecodeError: {exc}"), "json"
        return True, None, "json"
    if config.javascript and lower.endswith(_JS_SUFFIXES):
        ok, error = check_javascript(content, Path(lower).suffix, timeout=config.timeout_seconds)
        return ok, error, "node" if ok is not None else None
    return None, None, None


def _resolve_reference(source: str, reference: str) -> str | None:
    reference = reference.strip()
    if not reference or reference.startswith(("#", "/", "\\")) or _URL_SCHEME_RE.match(reference):
        return None
    if any(marker in reference for marker in _TEMPLATE_MARKERS):
        return None
    reference = reference.split("#", 1)[0].split("?", 1)[0]
    if not reference or reference.endswith("/"):
        return None
    base = posixpath.dirname(source.replace("\\", "/"))
    return posixpath.normpath(posixpath.join(base, reference))


def local_references(path: str, content: str) -> list[str]:
    """Return the local files an HTML page or an ES module refers to, resolved against ``path``.

    Absolute URLs, root-relative paths, fragments and templated values are
    skipped: the harness cannot know the web root or the rendered value.
    """
    lower = path.lower()
    found: list[str] = []
    if lower.endswith(_HTML_SUFFIXES):
        for match in _HTML_REFERENCE_RE.finditer(_HTML_COMMENT_RE.sub("", content)):
            target = _resolve_reference(path, match.group("src") or match.group("href") or "")
            if target is not None:
                found.append(target)
    elif lower.endswith(_JS_SUFFIXES):
        for match in _JS_IMPORT_RE.finditer(content):
            spec = match.group("spec")
            # Without an extension a bundler resolves the specifier; a browser would not.
            if posixpath.splitext(spec.split("?", 1)[0])[1]:
                target = _resolve_reference(path, spec)
                if target is not None:
                    found.append(target)
    return list(dict.fromkeys(found))[:_MAX_REFERENCES]


def _file_exists(runtime: Any, path: str) -> bool | None:
    from vassilflow.sandbox.tools import read_current_file_content

    try:
        read_current_file_content(runtime, path)
    except FileNotFoundError:
        return False
    except Exception:  # Unreadable (binary, denied, directory) is not proof of absence.
        return None
    return True


def _project_roots(path: str) -> list[str]:
    """Return the folders that may hold the backend of a written file, the project folder first.

    Only thread storage has a known layout; a file on another mount is not compared.
    """
    match = _THREAD_AREA_RE.match(posixpath.normpath(path.replace("\\", "/")))
    if match is None:
        return []
    area, project = match.group("area"), match.group("project")
    return [f"{area}/{project}", area] if project else [area]


def _tool_message(result: ToolMessage | Command, tool_call_id: str | None) -> ToolMessage | None:
    if isinstance(result, ToolMessage):
        return result
    if isinstance(result, Command) and isinstance(result.update, dict):
        for message in result.update.get("messages") or []:
            if isinstance(message, ToolMessage) and (not tool_call_id or message.tool_call_id == tool_call_id):
                return message
    return None


def _succeeded(message: ToolMessage) -> bool:
    meta = message.additional_kwargs.get(TOOL_META_KEY) if isinstance(message.additional_kwargs, dict) else None
    return message.status != "error" and not (isinstance(meta, dict) and meta.get("status") == "error")


def _exit_code(message: ToolMessage) -> int | None:
    meta = message.additional_kwargs.get(TOOL_META_KEY) if isinstance(message.additional_kwargs, dict) else None
    code = meta.get("exit_code") if isinstance(meta, dict) else None
    return code if isinstance(code, int) and not isinstance(code, bool) else None


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(block.get("text") or "") for block in content if isinstance(block, dict) and block.get("type") == "text")
    return str(content)


def _append(message: ToolMessage, text: str) -> None:
    if isinstance(message.content, list):
        message.content = [*message.content, {"type": "text", "text": text}]
    else:
        current = message.content if isinstance(message.content, str) else str(message.content)
        message.content = f"{current}\n\n{text}" if current else text


def _forget(evidence: dict[str, Any], path: str, seq: int) -> None:
    for name in ("checks", "refs", "api"):
        evidence.get(name, {}).pop(path, None)
    evidence.setdefault("ref_status", {})[path] = False
    evidence["writes"][path] = {"seq": seq, "tool": "delete_file"}


class WriteCheckMiddleware(AgentMiddleware):
    """Check written source files and record verification evidence for the run."""

    def __init__(self, config: WriteCheckConfig | None = None) -> None:
        super().__init__()
        self.config = config or WriteCheckConfig()
        self._lock = threading.Lock()

    @classmethod
    def from_config(cls, config: WriteCheckConfig) -> WriteCheckMiddleware:
        return cls(config)

    def release_policy_parameters(self) -> dict[str, Any]:
        return self.config.model_dump(mode="json")

    # -- evidence -----------------------------------------------------------------

    def _evidence(self, runtime: Any) -> dict[str, Any] | None:
        context = getattr(runtime, "context", None)
        if not isinstance(context, dict):
            return None
        evidence = context.get(RUN_EVIDENCE_CONTEXT_KEY)
        if not isinstance(evidence, dict):
            evidence = new_evidence()
            context[RUN_EVIDENCE_CONTEXT_KEY] = evidence
        return evidence

    def _record(self, runtime: Any, update: Callable[[dict[str, Any], int], None]) -> None:
        with self._lock:
            evidence = self._evidence(runtime)
            if evidence is None:
                return
            evidence["seq"] = int(evidence.get("seq") or 0) + 1
            update(evidence, evidence["seq"])

    def _record_write(self, runtime: Any, tool: str, path: str, ok: bool | None, error: str | None, checker: str | None) -> None:
        def update(evidence: dict[str, Any], seq: int) -> None:
            evidence["writes"][path] = {"seq": seq, "tool": tool}
            if ok is None:
                evidence["checks"].pop(path, None)
            else:
                evidence["checks"][path] = {"seq": seq, "ok": ok, "error": error, "checker": checker}

        self._record(runtime, update)

    def _record_references(self, runtime: Any, path: str, references: list[str] | None) -> list[str]:
        """Record ``path`` as existing and its references; return the ones that do not exist."""
        with self._lock:
            evidence = self._evidence(runtime)
            if evidence is None:
                return []
            status = evidence.setdefault("ref_status", {})
            status[path] = True
            refs = evidence.setdefault("refs", {})
            if references is not None:
                refs[path] = references
            known = {target: status.get(target) for target in references or ()}
        # Probe outside the lock; a file created by another tool is found here too.
        probed = {target: _file_exists(runtime, target) for target, state in known.items() if state is not True}
        with self._lock:
            evidence = self._evidence(runtime)
            if evidence is None:
                return []
            evidence["ref_status"].update(probed)
        return [target for target in references or () if probed.get(target, known.get(target)) is False]

    def _api_mismatches(self, runtime: Any, path: str, content: str) -> tuple[list[str], list[str]]:
        """Return the certain API mismatches of a frontend file, and the routes that do exist next to them."""
        calls = api_calls(path, content)
        if not calls:
            return [], []
        from vassilflow.sandbox.project_routes import project_routes

        table: RouteTable | None = None
        for root in _project_roots(path):
            try:
                table = project_routes(runtime, root)
            except Exception as exc:  # A folder that cannot be searched proves nothing.
                logger.debug("API route lookup below %s failed: %s", root, type(exc).__name__)
            if table is not None:
                break
        if table is None:
            return [], []
        wrong = [finding for finding in compare(calls, table) if finding.result in ("unknown_path", "wrong_method")][:_MAX_API_MISMATCHES]
        routes = dict.fromkeys(route for finding in wrong for route in table.under(finding.call.path))
        return [describe_mismatch(finding) for finding in wrong], list(routes)

    def _record_api(self, runtime: Any, path: str, mismatches: list[str]) -> None:
        with self._lock:
            evidence = self._evidence(runtime)
            if evidence is None:
                return
            recorded = evidence.setdefault("api", {})
            if mismatches:
                recorded[path] = mismatches
            else:
                recorded.pop(path, None)

    def _recheck_api(self, runtime: Any) -> None:
        """Compare files with an open mismatch again; the backend may have gained the route since."""
        with self._lock:
            evidence = self._evidence(runtime)
            open_files = list((evidence or {}).get("api") or {})
        if not open_files:
            return
        from vassilflow.sandbox.tools import read_current_file_content

        for path in open_files:
            try:
                content = read_current_file_content(runtime, path)
            except FileNotFoundError:
                content = ""
            except Exception:
                continue
            self._record_api(runtime, path, self._api_mismatches(runtime, path, content)[0])

    def _record_test(self, runtime: Any, tool: str, outcome: str) -> None:
        def update(evidence: dict[str, Any], seq: int) -> None:
            evidence["tests"] = [*evidence["tests"], {"seq": seq, "tool": tool, "outcome": outcome}][-_MAX_TESTS:]

        self._record(runtime, update)

    # -- classification -----------------------------------------------------------

    def _test_outcome(self, tool: str, args: dict[str, Any], message: ToolMessage) -> str | None:
        if tool in self.config.test_tools:
            code = _exit_code(message)
            # pytest's 5 says that it found no tests, as in a JavaScript project. Nothing was checked, so nothing failed.
            if code is None or (code == 5 and tool in DEFAULT_TEST_TOOLS):
                return None
            return "passed" if code == 0 else "failed"
        if tool != "bash":
            return None
        command = args.get("command")
        if not isinstance(command, str) or not _TEST_COMMAND_RE.search(command):
            return None
        if not _succeeded(message):
            return "failed"
        from vassilflow.subagents.acceptance_checks import summarize_test_output

        outcome = summarize_test_output(_text(message.content))
        return outcome if outcome in ("passed", "failed") else None

    def _check_written(self, request: ToolCallRequest, message: ToolMessage) -> None:
        tool = str(request.tool_call.get("name") or "")
        args = request.tool_call.get("args") if isinstance(request.tool_call.get("args"), dict) else {}
        path = args.get("path")
        if not isinstance(path, str) or not path:
            return
        ok: bool | None = None
        error: str | None = None
        checker: str | None = None
        try:
            from vassilflow.sandbox.tools import read_current_file_content

            content = read_current_file_content(request.runtime, path)
            ok, error, checker = check_source(path, content, self.config)
        except Exception as exc:  # The write succeeded; a failed read-back leaves the file unchecked.
            content = None
            logger.debug("Write check could not read %s back: %s", path, type(exc).__name__)
        self._record_write(request.runtime, tool, path, ok, error, checker)
        references = local_references(path, content) if content is not None and self.config.references else None
        missing = self._record_references(request.runtime, path, references)
        if missing:
            shown = ", ".join(missing[:5]) + (f" and {len(missing) - 5} more" if len(missing) > 5 else "")
            _append(
                message,
                f"[Write check] {path} refers to files that do not exist: {shown}. Create them or fix the references before you report this work as done.",
            )
        if content is not None and self.config.api_contract:
            self._check_api(request.runtime, message, path, content)
        if ok is None:
            return
        message.additional_kwargs[WRITE_CHECK_KEY] = {"path": path, "ok": ok, "checker": checker, **({"error": error} if error else {})}
        if ok is False:
            _append(
                message,
                f"[Write check] {path} does not parse ({checker}): {error}. The file was written as given. Fix it and check it again before you report this work as done.",
            )

    def _record_changes(self, request: ToolCallRequest, tool: str, message: ToolMessage) -> None:
        """Files that a script saved, or one that was deleted: earlier tests say nothing about them any more."""
        if tool == "delete_file":
            path = (request.tool_call.get("args") or {}).get("path")
            self._record(request.runtime, lambda evidence, seq: _forget(evidence, str(path), seq))
            return
        for path in (message.additional_kwargs.get("saved_files") or [])[:_MAX_SAVED]:
            self._record_write(request.runtime, tool, path, None, None, None)
            self._record_references(request.runtime, path, None)

    def _check_api(self, runtime: Any, message: ToolMessage, path: str, content: str) -> None:
        if path.lower().endswith(".py"):
            self._recheck_api(runtime)
            return
        if not path.lower().endswith(FRONTEND_SUFFIXES):
            return
        mismatches, routes = self._api_mismatches(runtime, path, content)
        self._record_api(runtime, path, mismatches)
        if mismatches:
            shown = "; ".join(mismatches[:5]) + (f"; and {len(mismatches) - 5} more" if len(mismatches) > 5 else "")
            known = f" Routes the backend declares there: {', '.join(routes[:12])}." if routes else ""
            _append(
                message,
                f"[Write check] {path} calls API routes the backend does not declare: {shown}.{known} Fix the calls, or add the routes to the backend, before you report this work as done.",
            )

    def _after_tool(self, request: ToolCallRequest, result: ToolMessage | Command) -> None:
        tool = str(request.tool_call.get("name") or "")
        message = _tool_message(result, request.tool_call.get("id"))
        if message is None:
            return
        if tool in WRITE_TOOLS:
            if _succeeded(message):
                self._check_written(request, message)
            return
        if tool in ("run_python", "delete_file") and _succeeded(message):
            self._record_changes(request, tool, message)
        if tool in ("bash", "task", "run_python", "delete_file") and self.config.api_contract:
            self._recheck_api(request.runtime)
        args = request.tool_call.get("args") if isinstance(request.tool_call.get("args"), dict) else {}
        outcome = self._test_outcome(tool, args, message)
        if outcome is not None:
            self._record_test(request.runtime, tool, outcome)

    @override
    def wrap_tool_call(self, request: ToolCallRequest, handler: Callable[[ToolCallRequest], ToolMessage | Command]) -> ToolMessage | Command:
        result = handler(request)
        if self.config.enabled:
            try:
                self._after_tool(request, result)
            except Exception:
                logger.warning("Write check failed open", exc_info=True)
        return result

    @override
    async def awrap_tool_call(self, request: ToolCallRequest, handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command]]) -> ToolMessage | Command:
        result = await handler(request)
        if self.config.enabled:
            try:
                await asyncio.to_thread(self._after_tool, request, result)
            except Exception:
                logger.warning("Write check failed open", exc_info=True)
        return result
