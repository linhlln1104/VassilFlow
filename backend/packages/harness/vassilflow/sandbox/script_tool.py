"""Run one Python script of a harness-search run in the offline project container.

Only a run whose server-pinned harness overlay asks for it gets this tool, and
only while the operator names an environment in ``harness_search.script_environment``.
The script sees a copy of the thread's files. It has no network, no credentials,
no host path and no way to write back; the printed text is all that leaves the
container, and the host stores it when the agent asks for that.
"""

from __future__ import annotations

import logging
import stat
import threading
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from langchain.tools import tool
from langchain_core.messages import ToolMessage

from vassilflow.config.paths import VIRTUAL_PATH_PREFIX, get_paths
from vassilflow.harness_search.overlay import SCRIPTS_UPLOAD_SUBDIR, SKILLS_UPLOAD_SUBDIR, runs_code
from vassilflow.runtime.context_keys import HARNESS_OVERLAY_CONTEXT_KEY
from vassilflow.runtime.user_context import resolve_runtime_user_id
from vassilflow.sandbox.exceptions import SandboxAuthorizationError, SandboxCapacityExceededError
from vassilflow.sandbox.lease import run_sync_lifecycle_operation
from vassilflow.sandbox.local.local_sandbox import LocalSandbox
from vassilflow.sandbox.project_runner import ScriptResult, run_script
from vassilflow.sandbox.project_tools import _app_config, _check_segment, _directory, _plain, _snapshot
from vassilflow.sandbox.security import uses_local_sandbox_provider
from vassilflow.sandbox.tools import _sandbox_capacity_result, _sandbox_failure, _sandbox_result, ensure_sandbox_initialized_async, get_thread_data, validate_local_tool_path
from vassilflow.tools.types import Runtime

logger = logging.getLogger(__name__)

NAME = "run_python"
_AREAS = frozenset({"workspace", "outputs", "uploads"})
_MAX_ARGS, _MAX_ARG = 20, 1000


def script_image(context: dict, app_config: Any) -> str | None:
    """The operator's image for scripts, for a run that the host lets run code; None for every other run."""
    if any(context.get(key) for key in ("is_bootstrap", "is_subagent", "channel_name")) or not runs_code(context.get(HARNESS_OVERLAY_CONTEXT_KEY)):
        return None
    settings = getattr(app_config, "harness_search", None)
    checks = getattr(app_config, "project_checks", None)
    if settings is None or checks is None or not uses_local_sandbox_provider(app_config):
        return None
    return checks.image(settings.script_environment)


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
    data, _, _ = _snapshot(user_data, thread_data=thread_data, areas=_AREAS)
    return data, "/".join(segments)


def relative_args(args: Sequence[str]) -> list[str]:
    """Arguments as the copy sees them: its folder takes the place of the virtual root."""
    if len(args) > _MAX_ARGS or any(len(arg) > _MAX_ARG or "\0" in arg for arg in args):
        raise ValueError(f"at most {_MAX_ARGS} arguments of {_MAX_ARG} characters")
    return [arg.replace(f"{VIRTUAL_PATH_PREFIX}/", "") for arg in args]


def _capture_for(runtime: Runtime, sandbox: LocalSandbox, path: str) -> tuple[bytes, str]:
    thread_data = get_thread_data(runtime)
    if not thread_data:
        raise PermissionError
    validate_local_tool_path(path, thread_data, read_only=True)
    _segments(path)
    user_data = get_paths().sandbox_user_data_dir(runtime.context["thread_id"], user_id=resolve_runtime_user_id(runtime))
    if user_data.joinpath(*_segments(path)) != Path(sandbox._resolve_path(path)):
        raise PermissionError
    return capture(user_data, path, thread_data)


def _save(runtime: Runtime, sandbox: LocalSandbox, path: str, text: str) -> None:
    validate_local_tool_path(path, get_thread_data(runtime))
    if not path.startswith((f"{VIRTUAL_PATH_PREFIX}/outputs/", f"{VIRTUAL_PATH_PREFIX}/workspace/")):
        raise PermissionError
    sandbox.update_file(path, text.encode("utf-8"))


def describe(result: ScriptResult, saved: str = "") -> str:
    parts = [f"exit code: {result.exit_code}"]
    if saved:
        parts.append(f"The printed text ({len(result.stdout.encode()):,} bytes) was saved to {saved}.")
    elif result.stdout.strip():
        parts.append(result.stdout.rstrip())
    if result.stderr.strip():
        parts += ["messages:", result.stderr.rstrip()]
    return "\n".join(parts)


@tool(NAME, parse_docstring=True)
async def run_python(runtime: Runtime, path: str, args: list[str] | None = None, save_as: str = "", description: str = "") -> str | ToolMessage:
    """Run a Python script on a copy of this chat's files, offline. Use it for calculations, joins and checks instead of working by hand.

    The working directory holds the folders workspace, outputs and uploads, so a script opens
    for example `workspace/orders.csv`. What it writes there is lost: print the result. Only
    Python's standard library is certain to exist. It may run for 90 seconds.

    Args:
        path: The script: a .py file below /mnt/user-data/workspace or /mnt/user-data/outputs, or one of the harness.
        args: Arguments of the script, for example file paths.
        save_as: Absolute path below /mnt/user-data/outputs or /mnt/user-data/workspace. The printed text becomes this file, when the script ends with exit code 0.
        description: Short progress label.
    """
    context = runtime.context or {}
    image = script_image(context, await _app_config(context))
    if not image:
        return _sandbox_failure(runtime, NAME, "Error: This run may not run scripts.", category="permission")
    cancelled = threading.Event()
    try:
        arguments = relative_args(args or [])
        sandbox = await ensure_sandbox_initialized_async(runtime)
        if not isinstance(sandbox, LocalSandbox) or sandbox.id != f"local:{resolve_runtime_user_id(runtime)}:{context['thread_id']}":
            raise PermissionError
        data, script = await run_sync_lifecycle_operation(_capture_for, runtime, sandbox, path)
        result = await run_sync_lifecycle_operation(run_script, image, data, cancelled, script, arguments, _on_cancel=cancelled.set)
        saved = ""
        if save_as and result.exit_code == 0:
            await run_sync_lifecycle_operation(_save, runtime, sandbox, save_as, result.stdout)
            saved = save_as
        failed = result.exit_code != 0
        return _sandbox_result(runtime, NAME, describe(result, saved), status="error" if failed else "success", error_type="unknown" if failed else None, exit_code=result.exit_code)
    except SandboxCapacityExceededError as error:
        return _sandbox_capacity_result(runtime, error, NAME)
    except ValueError as error:
        return _sandbox_failure(runtime, NAME, f"Error: {error}.", category="validation")
    except (FileNotFoundError, NotADirectoryError) as error:
        return _sandbox_failure(runtime, NAME, "Error: Script not found. Check its path with ls.", error, category="not_found")
    except (PermissionError, SandboxAuthorizationError) as error:
        return _sandbox_failure(runtime, NAME, "Error: Access denied. Give a .py file below workspace or outputs, or a script of the harness, and save below workspace or outputs. Links are unsupported.", error)
    except OverflowError:
        return _sandbox_failure(runtime, NAME, "Error: Too much data. The chat's files are limited to 1500 entries and 16 MiB, the printed text to 1 MiB.")
    except TimeoutError as error:
        return _sandbox_failure(runtime, NAME, "Error: The script took longer than 90 seconds, or every runner stayed busy.", error)
    except Exception as error:
        logger.warning("Harness script failed to start: %s", type(error).__name__)
        return _sandbox_failure(runtime, NAME, "Error: Could not start the isolated runner.", error)
