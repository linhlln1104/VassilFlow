"""Grant project checks on local thread files without admitting a host shell."""

import asyncio
import errno
import io
import json
import logging
import os
import re
import stat
import threading
import uuid
import zipfile
from pathlib import Path

from langchain.tools import tool
from langchain_core.messages import ToolMessage

from vassilflow.agents.interaction_policy import resolve_run_interaction_policy
from vassilflow.config.paths import VIRTUAL_PATH_PREFIX, get_paths
from vassilflow.runtime.context_keys import PROJECT_CHECKS_CONTEXT_KEY, PROJECT_CONTEXT_KEY, PROJECT_TEST_CONTEXT_KEY
from vassilflow.runtime.user_context import resolve_runtime_user_id
from vassilflow.sandbox.exceptions import SandboxAuthorizationError, SandboxCapacityExceededError
from vassilflow.sandbox.lease import run_sync_lifecycle_operation
from vassilflow.sandbox.local.local_sandbox import LocalSandbox, _open_regular_file
from vassilflow.sandbox.project_runner import run_pytest
from vassilflow.sandbox.security import uses_local_sandbox_provider
from vassilflow.sandbox.tools import _sandbox_capacity_result, _sandbox_failure, _sandbox_result, ensure_sandbox_initialized_async, get_thread_data, mask_local_paths_in_output, validate_local_tool_path
from vassilflow.tools.types import Runtime
from vassilflow.utils.host_paths import windows_incompatible_segment

logger = logging.getLogger(__name__)

_MAX_FILES = 1500
_MAX_BYTES = 16 * 1024 * 1024
_IGNORED = {"__pycache__", "node_modules", "venv", "id_rsa", "id_ed25519", "credentials.json", "secrets.json"}
_KEY_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".pyc")
_EXCLUDED_SUFFIXES = (*_KEY_SUFFIXES, ".db", ".sqlite", ".sqlite3", ".zip")


def _interactive_project(context: dict, user_id: str) -> str | None:
    # Only the operator declares an image: in the Gateway process environment
    # or in config.yaml. Never accept an image, command, mount, project ID or
    # user ID as a tool input.
    snapshot = context.get(PROJECT_CONTEXT_KEY)
    if not isinstance(snapshot, dict) or not snapshot.get("project_id") or not user_id or not context.get("thread_id"):
        return None
    if any(context.get(key) for key in ("is_bootstrap", "is_subagent", "agent_name", "channel_name", "_hitl_disabled_resume_escape")):
        return None
    if not resolve_run_interaction_policy({"context": context}).allows_clarification:
        return None
    return snapshot["project_id"]


def _host_test_project(context: dict, user_id: str) -> str | None:
    """The project a host-started run may test: harness search rollouts and work board steps.

    The Gateway pins it at admission. It opens the test runner only, never the
    ZIP export or the Windows tools, and it does not reach the run's subagents.
    """
    project_id = context.get(PROJECT_TEST_CONTEXT_KEY)
    if not isinstance(project_id, str) or not project_id or not user_id or not context.get("thread_id"):
        return None
    if any(context.get(key) for key in ("is_bootstrap", "is_subagent", "channel_name", "_hitl_disabled_resume_escape")):
        return None
    return project_id


def _granted_image(project_id: str, user_id: str) -> str | None:
    """The image that the operator granted this owner and project in the process environment."""
    try:
        grants = json.loads(os.environ.get("VASSILFLOW_PROJECT_TEST_RUNNERS", "[]"))
    except ValueError:
        return None
    for grant in grants if isinstance(grants, list) else []:
        if isinstance(grant, dict) and grant.get("user_id") == user_id and grant.get("project_id") == project_id:
            image = grant.get("image_id")
            if isinstance(image, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", image):
                return image
    return None


def check_image(project_id: str | None, user_id: str, app_config, checks: dict | None) -> str | None:
    """The image a project's code runs in: the operator's grant, or the environment that its owner switched on.

    ``checks`` is the project's stored choice. It holds a name only; the image
    comes from the operator's config as it is now.
    """
    if not project_id or not user_id:
        return None
    if image := _granted_image(project_id, user_id):
        return image
    if not isinstance(checks, dict) or checks.get("project_id") != project_id:
        return None
    config = getattr(app_config, "project_checks", None)
    return config.image(checks.get("environment")) if config is not None else None


def _project_image(context: dict, user_id: str, app_config=None, *, testing: bool = False) -> str | None:
    """The image for this run. Without ``testing`` only the operator's own grant counts: it opens the ZIP export too."""
    project_id = _interactive_project(context, user_id) or (_host_test_project(context, user_id) if testing else None)
    if not project_id:
        return None
    return check_image(project_id, user_id, app_config, context.get(PROJECT_CHECKS_CONTEXT_KEY)) if testing else _granted_image(project_id, user_id)


def project_tools(context: dict, user_id: str, app_config) -> list:
    from vassilflow.config.hitl_approval_config import windows_project_owner

    if not uses_local_sandbox_provider(app_config):
        return []
    available = [run_project_tests] if _project_image(context, user_id, app_config, testing=True) else []
    if available:
        from vassilflow.sandbox.project_page_tool import page_browser, try_project_page

        if page_browser(app_config):
            available.append(try_project_page)
    if _project_image(context, user_id):
        available.append(export_project_zip)
    if windows_project_owner(user_id) and _interactive_project(context, user_id):
        from vassilflow.sandbox.project_windows import windows_tools

        available.extend(windows_tools())
    return available


def _check_segment(name: str) -> None:
    if name in {"", ".", ".."} or windows_incompatible_segment(name) or re.search(r'[\\/:*?"<>|\x00-\x1f]', name):
        raise PermissionError


def _plain(path: Path) -> os.stat_result:
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise PermissionError
    return info


def _directory(base: Path, directory: Path) -> None:
    current = base
    for segment in directory.relative_to(base).parts:
        _check_segment(segment)
        current = current / segment
        if not stat.S_ISDIR(_plain(current).st_mode):
            raise NotADirectoryError


def _snapshot(source: Path, *, thread_data: dict, single_file: str | None = None, areas: frozenset[str] | None = None, excluded: tuple[str, ...] = _EXCLUDED_SUFFIXES, max_bytes: int | None = None) -> tuple[bytes, int, int]:
    """Package regular files only. Fail the entire snapshot on an unsafe or unstable entry.

    ``areas`` limits it to these folders directly below ``source``.
    """
    max_bytes = max_bytes or _MAX_BYTES
    stream = io.BytesIO()
    count = skipped = scanned = total = 0
    pending = [source]
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        while pending:
            parent = pending.pop()
            if not stat.S_ISDIR(_plain(parent).st_mode) or parent.resolve(strict=True) != parent:
                raise PermissionError
            with os.scandir(parent) as entries:
                for entry in entries:
                    if single_file is not None and entry.name != single_file or areas is not None and parent == source and entry.name not in areas:
                        continue
                    scanned += 1
                    if scanned > _MAX_FILES or len(parent.relative_to(source).parts) > 32:
                        raise OverflowError
                    name = entry.name.lower()
                    if (name.startswith(".") and name not in {".env.example", ".gitignore"}) or name in _IGNORED or name.endswith(excluded):
                        skipped += 1
                        continue
                    _check_segment(entry.name)
                    path = Path(entry.path)
                    before = _plain(path)
                    if stat.S_ISDIR(before.st_mode):
                        if single_file:
                            raise PermissionError
                        pending.append(path)
                        continue
                    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or path.resolve(strict=True) != path:
                        raise PermissionError
                    if before.st_size > max_bytes - total:
                        raise OverflowError
                    with open(path, "rb", opener=_open_regular_file) as handle:
                        data = handle.read(max_bytes - total + 1)
                        after = os.fstat(handle.fileno())
                    if not os.path.samestat(before, after) or before.st_mtime_ns != after.st_mtime_ns or len(data) != before.st_size or after.st_nlink != 1:
                        raise OSError(errno.EBUSY, "Project changed during capture")
                    total += len(data)
                    # Local executable files can contain translated host paths.
                    # Restore virtual spellings before handing off text sources.
                    if b"\0" not in data:
                        try:
                            data = mask_local_paths_in_output(data.decode("utf8"), thread_data).encode("utf8")
                        except UnicodeDecodeError:
                            pass
                    # Keep approval digests stable across repeated captures of
                    # the same directory. ZipInfo omits host wall-clock time.
                    archive.writestr(zipfile.ZipInfo(path.relative_to(source).as_posix()), data, compress_type=zipfile.ZIP_DEFLATED)
                    count += 1
    if not count:
        raise FileNotFoundError
    return stream.getvalue(), count, skipped


def _prepare(runtime: Runtime, sandbox: LocalSandbox, path: str, *, export: bool, allow_file: bool = False, allow_area: bool = False) -> tuple[bytes | str, int, int]:
    thread_data = get_thread_data(runtime)
    if not thread_data:
        raise PermissionError
    validate_local_tool_path(path, thread_data, read_only=True)
    prefix = f"{VIRTUAL_PATH_PREFIX}/"
    if not path.startswith(prefix):
        raise PermissionError
    area, *segments = path[len(prefix) :].split("/")
    if area not in ("workspace", "outputs") or not segments and not allow_area:
        raise PermissionError
    for part in segments:
        _check_segment(part)
        if part.startswith("."):
            raise PermissionError
    paths = get_paths()
    thread_id = runtime.context["thread_id"]
    user_id = resolve_runtime_user_id(runtime)
    base = paths.base_dir.resolve(strict=True)
    user_data = paths.sandbox_user_data_dir(thread_id, user_id=user_id)
    source = user_data.joinpath(area, *segments)
    _directory(base, source.parent)
    single = allow_file and stat.S_ISREG(_plain(source).st_mode)
    if not single:
        _directory(source.parent, source)
    if source != Path(sandbox._resolve_path(path)) or Path(thread_data[f"{area}_path"]) != user_data / area:
        raise PermissionError
    data, count, skipped = _snapshot(source.parent if single else source, thread_data=thread_data, single_file=source.name if single else None)
    if not export:
        return data, count, skipped
    outputs = user_data / "outputs"
    _directory(base, outputs)
    filename = f"project-{uuid.uuid4().hex[:12]}.zip"
    virtual = f"{prefix}outputs/{filename}"
    validate_local_tool_path(virtual, thread_data)
    dest = outputs / filename
    resolved = sandbox._resolve_path_with_mapping(virtual)
    if sandbox._is_resolved_path_read_only(resolved) or dest != Path(resolved.path) or Path(thread_data["outputs_path"]) != outputs:
        raise PermissionError
    with dest.open("xb") as handle:
        try:
            handle.write(data)
            handle.flush()
        except OSError:
            handle.close()
            dest.unlink(missing_ok=True)
            raise
    return virtual, count, skipped


async def _app_config(context: dict):
    if (config := context.get("app_config")) is not None:
        return config
    from vassilflow.config.app_config import get_app_config

    return await asyncio.to_thread(get_app_config)


async def _invoke(runtime: Runtime, path: str, *, export: bool) -> str | ToolMessage:
    name = "export_project_zip" if export else "run_project_tests"
    user_id = resolve_runtime_user_id(runtime)
    context = runtime.context or {}
    image = _project_image(context, user_id, await _app_config(context), testing=not export)
    if not image:
        return _sandbox_failure(runtime, name, "Error: No project grant for this run.", category="permission")
    try:
        sandbox = await ensure_sandbox_initialized_async(runtime)
        if not isinstance(sandbox, LocalSandbox) or sandbox.id != f"local:{user_id}:{context['thread_id']}":
            raise PermissionError
        result, count, skipped = await run_sync_lifecycle_operation(_prepare, runtime, sandbox, path, export=export, allow_area=not export)
        details = f"{count} files, {skipped} excluded entries"
        if export:
            return _sandbox_result(runtime, name, f"ZIP created ({details}): {result}. Use present_files to deliver it.")
        assert isinstance(result, bytes)
        cancelled = threading.Event()
        output = await run_sync_lifecycle_operation(run_pytest, image, result, cancelled, _on_cancel=cancelled.set)
        none = " There are no Python tests in this folder, and this tool runs no others, so calling it again on the same files finds nothing." if output.exit_code == 5 else ""
        summary = f"Isolated pytest exit_code={output.exit_code} ({details}).{none} No service is left running.\n{output}"
        return _sandbox_result(runtime, name, summary, status="error" if output.exit_code else "success", error_type="unknown" if output.exit_code else None, exit_code=output.exit_code)
    except SandboxCapacityExceededError as error:
        return _sandbox_capacity_result(runtime, error, name)
    except (PermissionError, SandboxAuthorizationError) as error:
        return _sandbox_failure(runtime, name, "Error: Access denied. Select a regular project folder inside this chat's outputs or workspace. Links are unsupported.", error)
    except (FileNotFoundError, NotADirectoryError) as error:
        return _sandbox_failure(runtime, name, "Error: Project directory missing or empty. Check its path with ls.", error, category="not_found")
    except OverflowError:
        return _sandbox_failure(runtime, name, "Error: Choose a smaller project or reduce test output. Limits are 1500 entries, 16 MiB of source and 64 KiB of output.")
    except TimeoutError as error:
        return _sandbox_failure(runtime, name, "Error: Test runner busy or timed out.", error)
    except Exception as error:
        logger.warning("Project operation failed tool=%s type=%s", name, type(error).__name__)
        return _sandbox_failure(runtime, name, "Error: Could not prepare the snapshot or start the isolated runner. Check the project folder and local test image.", error)


@tool("run_project_tests", parse_docstring=True)
async def run_project_tests(runtime: Runtime, path: str, description: str = "") -> str | ToolMessage:
    """Run pytest in a fresh offline Docker copy of a Python project. Choose the directory containing pytest.ini or tests. No host shell, network, persistent server or write-back. Returns exit code and test output.

    Args:
        path: Absolute directory in this chat: /mnt/user-data/workspace, /mnt/user-data/outputs or a directory below them.
        description: Short progress label.
    """
    return await _invoke(runtime, path.rstrip("/"), export=False)


@tool("export_project_zip", parse_docstring=True)
async def export_project_zip(runtime: Runtime, path: str, description: str = "") -> str | ToolMessage:
    """Create a new downloadable source ZIP from a project folder in this chat.

    Excludes hidden files except .env.example and .gitignore, caches, dependency trees, databases and common key files.
    Deliver the returned ZIP path with present_files.

    Args:
        path: Absolute directory under /mnt/user-data/outputs/ or /mnt/user-data/workspace/.
        description: Short progress label.
    """
    return await _invoke(runtime, path.rstrip("/"), export=True)
