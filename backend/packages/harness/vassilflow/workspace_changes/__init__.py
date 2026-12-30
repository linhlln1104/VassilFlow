from .diff import compare_snapshots, get_changed_output_paths, get_changed_paths
from .recorder import build_thread_workspace_roots, capture_workspace_snapshot, record_workspace_changes
from .scanner import list_workspace_files, scan_workspace_roots
from .types import (
    WORKSPACE_CHANGES_EVENT_TYPE,
    WORKSPACE_CHANGES_METADATA_KEY,
    FileSnapshot,
    WorkspaceChangeLimits,
    WorkspaceChangeResult,
    WorkspaceChangeSummary,
    WorkspaceFileChange,
    WorkspaceRoot,
    WorkspaceSnapshot,
)

__all__ = [
    "WORKSPACE_CHANGES_EVENT_TYPE",
    "WORKSPACE_CHANGES_METADATA_KEY",
    "FileSnapshot",
    "WorkspaceChangeLimits",
    "WorkspaceChangeResult",
    "WorkspaceChangeSummary",
    "WorkspaceFileChange",
    "WorkspaceRoot",
    "WorkspaceSnapshot",
    "build_thread_workspace_roots",
    "capture_workspace_snapshot",
    "compare_snapshots",
    "get_changed_output_paths",
    "get_changed_paths",
    "get_workspace_changes_response",
    "list_workspace_files",
    "record_workspace_changes",
    "scan_workspace_roots",
]


def __getattr__(name: str):
    # `.api` reads `vassilflow.runtime.user_context` for the AUTO sentinel, and
    # importing that package runs `vassilflow.runtime`'s init, which imports
    # `.runs` -> `worker` -> this package. Resolving it lazily keeps this
    # package importable as a process's first import instead of failing with
    # ImportError while its own names are still unbound.
    if name == "get_workspace_changes_response":
        from .api import get_workspace_changes_response

        globals()[name] = get_workspace_changes_response
        return get_workspace_changes_response
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
