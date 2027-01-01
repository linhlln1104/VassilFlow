"""Let an agent delete one file of its chat, in a way that the owner can undo."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from langchain.tools import tool
from langchain_core.messages import ToolMessage

from vassilflow.config.paths import VIRTUAL_PATH_PREFIX, get_paths
from vassilflow.runtime.user_context import resolve_runtime_user_id
from vassilflow.sandbox.deleted_files import put_away, segments_of
from vassilflow.sandbox.exceptions import SandboxAuthorizationError, SandboxCapacityExceededError
from vassilflow.sandbox.lease import run_sync_lifecycle_operation
from vassilflow.sandbox.local.local_sandbox import LocalSandbox
from vassilflow.sandbox.security import uses_local_sandbox_provider
from vassilflow.sandbox.tools import _sandbox_capacity_result, _sandbox_failure, _sandbox_result, ensure_sandbox_initialized_async, get_thread_data, validate_local_tool_path
from vassilflow.tools.types import Runtime

logger = logging.getLogger(__name__)

NAME = "delete_file"


def delete_tools(context: dict, app_config: Any) -> list:
    """The tool for a chat or a step of the work board. Subagents and IM channels do without it."""
    if any(context.get(key) for key in ("is_bootstrap", "is_subagent", "channel_name")) or not uses_local_sandbox_provider(app_config):
        return []
    return [delete_file]


def _delete(runtime: Runtime, sandbox: LocalSandbox, path: str) -> None:
    thread_data = get_thread_data(runtime)
    prefix = f"{VIRTUAL_PATH_PREFIX}/"
    if not thread_data or not path.startswith(prefix):
        raise PermissionError
    validate_local_tool_path(path, thread_data)
    rel = path.removeprefix(prefix)
    user_data = get_paths().sandbox_user_data_dir(runtime.context["thread_id"], user_id=resolve_runtime_user_id(runtime))
    resolved = sandbox._resolve_path_with_mapping(path)
    if user_data.joinpath(*segments_of(rel)) != Path(resolved.path) or sandbox._is_resolved_path_read_only(resolved):
        raise PermissionError
    put_away(user_data, rel)


@tool(NAME, parse_docstring=True)
async def delete_file(runtime: Runtime, path: str, description: str = "") -> str | ToolMessage:
    """Delete one file of this chat. Delete only what the user asked to remove, or a temporary file that you made yourself. To change a file, edit it instead.

    Takes one file at a time, no folders and no patterns. The owner can restore the file in the chat's Files panel.

    Args:
        path: Absolute path of the file below /mnt/user-data/workspace or /mnt/user-data/outputs.
        description: Short progress label.
    """
    context = runtime.context or {}
    try:
        sandbox = await ensure_sandbox_initialized_async(runtime)
        if not isinstance(sandbox, LocalSandbox) or sandbox.id != f"local:{resolve_runtime_user_id(runtime)}:{context['thread_id']}":
            raise PermissionError
        await run_sync_lifecycle_operation(_delete, runtime, sandbox, path)
        return _sandbox_result(runtime, NAME, f"Deleted {path}.")
    except SandboxCapacityExceededError as error:
        return _sandbox_capacity_result(runtime, error, NAME)
    except IsADirectoryError as error:
        return _sandbox_failure(runtime, NAME, "Error: This is a folder. Delete its files one by one; an empty folder does no harm.", error, category="validation")
    except (FileNotFoundError, NotADirectoryError) as error:
        return _sandbox_failure(runtime, NAME, "Error: File not found. Check its path with ls.", error, category="not_found")
    except (PermissionError, SandboxAuthorizationError) as error:
        return _sandbox_failure(runtime, NAME, "Error: Access denied. Give one regular file below /mnt/user-data/workspace or /mnt/user-data/outputs. Links are unsupported.", error)
    except Exception as error:
        logger.warning("A file could not be deleted: %s", type(error).__name__)
        return _sandbox_failure(runtime, NAME, "Error: The file could not be deleted.", error)
