"""Find the API routes and the frontend files of a project in the sandbox, without running it."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from vassilflow.utils.api_contract import FRONTEND_SUFFIXES, RouteTable, fastapi_routes

#: Lines that declare or register a FastAPI route, or an object that carries routes.
ROUTE_SOURCE_PATTERN = r"\b(APIRouter|FastAPI|include_router|add_api_route|add_route|mount)\(|^\s*@\w[\w.]*\.(get|post|put|patch|delete|head|options|api_route|route)\("
_MAX_MATCHES = 2000
_MAX_FILES = 200


def _search(runtime: Any, root: str, search: Callable[[Any, str], tuple[list[str], bool]]) -> tuple[list[str], bool]:
    """Run a sandbox search with ``read_file``'s path rules in both directions, so a result can be read back as is."""
    from vassilflow.sandbox import tools

    sandbox = tools.ensure_sandbox_initialized(runtime)
    thread_data = tools.get_thread_data(runtime) if tools.is_local_sandbox(runtime) else None
    target = tools._resolve_local_read_path(root, thread_data) if thread_data is not None else root
    paths, truncated = search(sandbox, target)
    if thread_data is not None:
        paths = [tools.mask_local_paths_in_output(path, thread_data) for path in paths]
    return list(dict.fromkeys(paths)), truncated


def find_files_containing(runtime: Any, root: str, pattern: str, *, glob: str) -> tuple[list[str], bool]:
    """Return the files below ``root`` with a line that matches, and whether the list may be incomplete."""

    def grep(sandbox: Any, target: str) -> tuple[list[str], bool]:
        matches, truncated = sandbox.grep(target, pattern, glob=glob, case_sensitive=True, max_results=_MAX_MATCHES)
        return [match.path for match in matches], truncated

    return _search(runtime, root, grep)


def find_frontend_files(runtime: Any, root: str) -> tuple[list[str], bool]:
    """Return the scripts and pages below ``root``, and whether the list may be incomplete."""
    paths, truncated = _search(runtime, root, lambda sandbox, target: sandbox.glob(target, "**/*", max_results=_MAX_MATCHES))
    return [path for path in paths if path.lower().endswith(FRONTEND_SUFFIXES)], truncated


def project_routes(runtime: Any, root: str, *, read: Callable[[Any, str], str] | None = None) -> RouteTable | None:
    """Return the FastAPI routes declared below ``root``, or ``None`` when there are none.

    A search or read that may have missed a file makes the table incomplete, so
    it can no longer prove that a route does not exist.
    """
    if read is None:
        from vassilflow.sandbox.tools import read_current_file_content as read

    paths, truncated = find_files_containing(runtime, root, ROUTE_SOURCE_PATTERN, glob="**/*.py")
    sources: dict[str, str] = {}
    unread = truncated or len(paths) > _MAX_FILES
    for path in paths[:_MAX_FILES]:
        try:
            sources[path] = read(runtime, path)
        except Exception:  # Denied, removed or not UTF-8: the routes inside stay unknown.
            unread = True
    table = fastapi_routes(sources)
    if table is not None and unread:
        table.complete = False
    return table
