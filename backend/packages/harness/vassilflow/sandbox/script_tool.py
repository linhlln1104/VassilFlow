"""Run one Python script of an agent in the offline project container.

A chat and a step of the work board get this tool while the operator names an
environment in ``project_checks.scripts``. A harness-search run gets it when its
server-pinned overlay asks for it, in ``harness_search.script_environment``.
The script sees a copy of the thread's files. It has no network, no credentials
and no host path. The printed text leaves the container, and with it the files
that the script made in the one folder that the agent named. The host checks
each of those before it writes it into the thread.
"""

from __future__ import annotations

import io
import logging
import stat
import threading
import uuid
import zipfile
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from langchain.tools import tool
from langchain_core.messages import ToolMessage

from vassilflow.agents.step_role import READ_STEP, step_role
from vassilflow.config.paths import VIRTUAL_PATH_PREFIX, get_paths
from vassilflow.harness_search.overlay import SCRIPTS_UPLOAD_SUBDIR, SKILLS_UPLOAD_SUBDIR, runs_code
from vassilflow.runtime.context_keys import HARNESS_OVERLAY_CONTEXT_KEY
from vassilflow.runtime.user_context import resolve_runtime_user_id
from vassilflow.sandbox.exceptions import SandboxAuthorizationError, SandboxCapacityExceededError
from vassilflow.sandbox.lease import run_sync_lifecycle_operation
from vassilflow.sandbox.local.local_sandbox import LocalSandbox
from vassilflow.sandbox.project_runner import MAX_RESULT_BYTES, MAX_RESULT_FILES, ScriptResult, run_script
from vassilflow.sandbox.project_tools import _IGNORED, _KEY_SUFFIXES, _app_config, _check_segment, _directory, _plain, _snapshot
from vassilflow.sandbox.security import uses_local_sandbox_provider
from vassilflow.sandbox.tools import _sandbox_capacity_result, _sandbox_failure, _sandbox_result, ensure_sandbox_initialized_async, get_thread_data, validate_local_tool_path
from vassilflow.tools.types import Runtime

logger = logging.getLogger(__name__)

NAME = "run_python"
_AREAS = frozenset({"workspace", "outputs", "uploads"})
_MAX_ARGS, _MAX_ARG, _MAX_CODE = 20, 1000, 100_000
# Uploads of a chat can be larger than a project's source.
_MAX_BYTES = 48 * 1024 * 1024
_MAX_LISTED = 20
# The middleware that records what a run wrote reads the saved paths here.
SAVED_FILES_KEY = "saved_files"


def script_image(context: dict, app_config: Any) -> str | None:
    """The operator's image for scripts, for a run that the host lets run code; None for every other run."""
    checks = getattr(app_config, "project_checks", None)
    if checks is None or any(context.get(key) for key in ("is_bootstrap", "is_subagent", "channel_name")) or not uses_local_sandbox_provider(app_config):
        return None
    if (overlay := context.get(HARNESS_OVERLAY_CONTEXT_KEY)) is None:
        return checks.image(checks.scripts)
    # An experiment compares harnesses, so only its own setting decides.
    settings = getattr(app_config, "harness_search", None)
    return checks.image(settings.script_environment) if settings is not None and runs_code(overlay) else None


def script_libraries(context: dict, app_config: Any) -> str:
    """What the operator says the image holds, for the prompt."""
    image = script_image(context, app_config)
    return next((" ".join(entry.description.split()) for entry in app_config.project_checks.environments if entry.image_id == image), "") if image else ""


def script_tools(context: dict, app_config: Any) -> list:
    return [run_python] if script_image(context, app_config) else []


def _segments(path: str) -> list[str]:
    prefix = f"{VIRTUAL_PATH_PREFIX}/"
    if not path.startswith(prefix):
        raise PermissionError
    segments = path.removeprefix(prefix).split("/")
    for segment in segments:
        _check_segment(segment)
        if segment.startswith("."):
            raise PermissionError
    if len(segments) < 2 or segments[0] not in _AREAS or PurePosixPath(path).suffix != ".py":
        raise PermissionError
    # Uploads are the user's data. Only the harness's own scripts run from there.
    if segments[0] == "uploads" and segments[1] not in (SCRIPTS_UPLOAD_SUBDIR, SKILLS_UPLOAD_SUBDIR):
        raise PermissionError
    return segments


def capture(user_data: Path, path: str, thread_data: Any) -> tuple[bytes, str]:
    """The thread's files as an archive, and the script's place in it."""
    segments = _segments(path)
    script = user_data.joinpath(*segments)
    _directory(user_data, script.parent)
    if not stat.S_ISREG(_plain(script).st_mode):
        raise FileNotFoundError(path)
    return _files(user_data, thread_data), "/".join(segments)


def _files(user_data: Path, thread_data: Any) -> bytes:
    # Archives and databases are data here. Keys stay out.
    data, _, _ = _snapshot(user_data, thread_data=thread_data, areas=_AREAS, excluded=_KEY_SUFFIXES, max_bytes=_MAX_BYTES)
    return data


def capture_with(user_data: Path, code: str, thread_data: Any) -> tuple[bytes, str]:
    """The thread's files and a script that exists only in the copy."""
    try:
        data = _files(user_data, thread_data)
    except FileNotFoundError:  # The chat has no files yet.
        data = b""
    name, stream = f"script_{uuid.uuid4().hex[:8]}.py", io.BytesIO(data)
    with zipfile.ZipFile(stream, "a", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, code)
    return stream.getvalue(), name


def result_folder(path: str) -> str:
    """The folder of the copy whose files come back, such as ``outputs/report``."""
    prefix = f"{VIRTUAL_PATH_PREFIX}/"
    segments = path.rstrip("/").removeprefix(prefix).split("/")
    if not path.startswith(prefix) or segments[0] not in ("workspace", "outputs"):
        raise PermissionError
    for segment in segments:
        _check_segment(segment)
        if segment.startswith("."):
            raise PermissionError
    return "/".join(segments)


def _accepted(user_data: Path, keep: str, name: str) -> bool:
    """Whether the host may write this file, which a container claims to have made."""
    segments = name.split("/")
    try:
        for segment in segments:
            _check_segment(segment)
            if segment.startswith(".") and segment not in (".env.example", ".gitignore"):
                return False
        if not name.startswith(f"{keep}/") or len(segments) > 32 or {segment.lower() for segment in segments} & _IGNORED or name.lower().endswith(_KEY_SUFFIXES):
            return False
        current = user_data
        for index, segment in enumerate(segments):
            current = current / segment
            try:
                info = _plain(current)
            except FileNotFoundError:
                return True
            if not (stat.S_ISDIR(info.st_mode) if index < len(segments) - 1 else stat.S_ISREG(info.st_mode) and info.st_nlink == 1):
                return False
    except OSError:
        return False
    return True


def save_files(user_data: Path, sandbox: LocalSandbox, thread_data: Any, keep: str, files: Sequence[tuple[str, bytes]]) -> tuple[list[str], list[str], list[str]]:
    """Write a script's files into the thread. Returns the new, the replaced and the refused ones."""
    new: list[str] = []
    replaced: list[str] = []
    refused: list[str] = []
    seen: set[str] = set()
    for name, data in files:
        # Two names that differ in case only are one file on Windows.
        if name.casefold() in seen or not _accepted(user_data, keep, name):
            refused.append(name)
            continue
        seen.add(name.casefold())
        path = f"{VIRTUAL_PATH_PREFIX}/{name}"
        if b"\0" not in data:
            # The copy lives elsewhere. A text that names a file of it means the thread's.
            try:
                data = data.decode("utf-8").replace("/tmp/project/", f"{VIRTUAL_PATH_PREFIX}/").encode("utf-8")
            except UnicodeDecodeError:
                pass
        target = user_data / name
        exists = target.is_file()
        try:
            validate_local_tool_path(path, thread_data)
            if target != Path(sandbox._resolve_path(path)):
                raise PermissionError
            sandbox.update_file(path, data)
        except OSError:
            refused.append(name)
            continue
        (replaced if exists else new).append(path)
    return new, replaced, refused


def relative_args(args: Sequence[str]) -> list[str]:
    """Arguments as the copy sees them: its folder takes the place of the virtual root."""
    if len(args) > _MAX_ARGS or any(len(arg) > _MAX_ARG or "\0" in arg for arg in args):
        raise ValueError(f"at most {_MAX_ARGS} arguments of {_MAX_ARG} characters")
    return [arg.replace(f"{VIRTUAL_PATH_PREFIX}/", "") for arg in args]


def _user_data(runtime: Runtime) -> Path:
    return get_paths().sandbox_user_data_dir(runtime.context["thread_id"], user_id=resolve_runtime_user_id(runtime))


def _capture_for(runtime: Runtime, sandbox: LocalSandbox, path: str, code: str) -> tuple[bytes, str]:
    thread_data = get_thread_data(runtime)
    if not thread_data:
        raise PermissionError
    user_data = _user_data(runtime)
    if code:
        return capture_with(user_data, code, thread_data)
    validate_local_tool_path(path, thread_data, read_only=True)
    _segments(path)
    if user_data.joinpath(*_segments(path)) != Path(sandbox._resolve_path(path)):
        raise PermissionError
    return capture(user_data, path, thread_data)


def _save(runtime: Runtime, sandbox: LocalSandbox, path: str, text: str) -> None:
    validate_local_tool_path(path, get_thread_data(runtime))
    if not path.startswith((f"{VIRTUAL_PATH_PREFIX}/outputs/", f"{VIRTUAL_PATH_PREFIX}/workspace/")):
        raise PermissionError
    sandbox.update_file(path, text.encode("utf-8"))


def _named(names: Sequence[str]) -> str:
    return ", ".join(names[:_MAX_LISTED]) + (f" and {len(names) - _MAX_LISTED} more" if len(names) > _MAX_LISTED else "")


def describe_files(result: ScriptResult, folder: str | None, new: Sequence[str] = (), replaced: Sequence[str] = (), refused: Sequence[str] = ()) -> str:
    """What became of the files that the script wrote."""
    if result.exit_code and result.files:
        return "The script failed, so none of its files was saved."
    lines = [f"{label}: {_named(names)}" for label, names in (("new files", new), ("replaced files", replaced), ("refused files (hidden, a key, a link or an unusable name)", refused)) if names]
    if result.too_much:
        lines.append(f"The script made more than {MAX_RESULT_FILES} files or {MAX_RESULT_BYTES // 1024 // 1024} MiB, so none was saved.")
    if result.lost:
        lines.append(f"NOT saved: {_named(result.lost)}." + (f" Only files below {folder} come back; write there, or give another save_dir." if folder else " This run cannot save files."))
    return "\n".join(lines)


def describe(result: ScriptResult, saved: str = "") -> str:
    parts = [f"exit code: {result.exit_code}"]
    if saved:
        parts.append(f"The printed text ({len(result.stdout.encode()):,} bytes) was saved to {saved}.")
    elif result.stdout.strip():
        parts.append(result.stdout.rstrip())
    if result.stderr.strip():
        parts += ["messages:", result.stderr.rstrip()]
    return "\n".join(parts)


# LangChain renames a parameter called `args`, and every call then fails.
@tool(NAME, parse_docstring=True)
async def run_python(
    runtime: Runtime,
    path: str = "",
    arguments: list[str] | None = None,
    save_as: str = "",
    description: str = "",
    code: str = "",
    save_dir: str = f"{VIRTUAL_PATH_PREFIX}/outputs",
) -> str | ToolMessage:
    """Run Python on a copy of this chat's files, offline. Use it for calculations, joins and checks, to read files that are not plain text, to unpack archives, and to make files such as .xlsx or .docx.

    The working directory holds the folders workspace, outputs and uploads, so a script opens
    for example `uploads/orders.csv`. The files that it makes or changes below `save_dir` are
    saved in the chat when it ends with exit code 0; whatever it writes elsewhere is lost. Without a network nothing can be
    downloaded or installed. It may run for 90 seconds.

    Args:
        path: A script file: a .py file below /mnt/user-data/workspace or /mnt/user-data/outputs, or one of the harness. Leave it out when you give code.
        arguments: Arguments of the script, for example file paths.
        save_as: Absolute path below /mnt/user-data/outputs or /mnt/user-data/workspace. The printed text becomes this file, when the script ends with exit code 0.
        description: Short progress label.
        code: The Python code itself, for a script that need not stay. Give either path or code.
        save_dir: The one folder whose new and changed files are saved: /mnt/user-data/outputs, /mnt/user-data/workspace or a folder below them. It exists when the script starts.
    """
    context = runtime.context or {}
    image = script_image(context, await _app_config(context))
    if not image:
        return _sandbox_failure(runtime, NAME, "Error: This run may not run scripts.", category="permission")
    cancelled = threading.Event()
    try:
        if bool(path) == bool(code.strip()) or len(code) > _MAX_CODE:
            raise ValueError(f"give either path or code, and at most {_MAX_CODE:,} characters of code")
        argv = relative_args(arguments or [])
        # A step that only reads, such as a review, looks at files and leaves none.
        reads_only = step_role(context) == READ_STEP
        keep = None if reads_only else result_folder(save_dir)
        if reads_only and save_as:
            raise PermissionError
        sandbox = await ensure_sandbox_initialized_async(runtime)
        if not isinstance(sandbox, LocalSandbox) or sandbox.id != f"local:{resolve_runtime_user_id(runtime)}:{context['thread_id']}":
            raise PermissionError
        data, script = await run_sync_lifecycle_operation(_capture_for, runtime, sandbox, path, code)
        result = await run_sync_lifecycle_operation(run_script, image, data, cancelled, script, argv, keep, _on_cancel=cancelled.set)
        saved, new, replaced, refused = "", [], [], []
        if keep and result.files and result.exit_code == 0:
            new, replaced, refused = await run_sync_lifecycle_operation(save_files, _user_data(runtime), sandbox, get_thread_data(runtime), keep, result.files)
        if save_as and result.exit_code == 0:
            await run_sync_lifecycle_operation(_save, runtime, sandbox, save_as, result.stdout)
            saved = save_as
        failed = result.exit_code != 0
        text = "\n".join(part for part in (describe(result, saved), describe_files(result, save_dir if keep else None, new, replaced, refused)) if part)
        answer = _sandbox_result(runtime, NAME, text, status="error" if failed else "success", error_type="unknown" if failed else None, exit_code=result.exit_code)
        if isinstance(answer, ToolMessage) and (written := [*new, *replaced, *([saved] if saved else [])]):
            answer.additional_kwargs[SAVED_FILES_KEY] = written
        return answer
    except SandboxCapacityExceededError as error:
        return _sandbox_capacity_result(runtime, error, NAME)
    except ValueError as error:
        return _sandbox_failure(runtime, NAME, f"Error: {error}.", category="validation")
    except (FileNotFoundError, NotADirectoryError) as error:
        return _sandbox_failure(runtime, NAME, "Error: Script not found. Check its path with ls.", error, category="not_found")
    except (PermissionError, SandboxAuthorizationError) as error:
        return _sandbox_failure(
            runtime, NAME, "Error: Access denied. Give code, a .py file below workspace or outputs, or a script of the harness, and save below workspace or outputs. Links are unsupported, and a step that only reads saves nothing.", error
        )
    except OverflowError:
        return _sandbox_failure(runtime, NAME, f"Error: Too much data. The chat's files are limited to 1500 entries and {_MAX_BYTES // 1024 // 1024} MiB, the printed text to 1 MiB.")
    except TimeoutError as error:
        return _sandbox_failure(runtime, NAME, "Error: The script took longer than 90 seconds, or every runner stayed busy.", error)
    except Exception as error:
        logger.warning("Agent script failed to start: %s", type(error).__name__)
        return _sandbox_failure(runtime, NAME, "Error: Could not start the isolated runner.", error)
