"""Files that an agent deleted in a chat, kept beside the chat's folders until the chat itself is deleted.

An entry is a folder with the file and a note of where it was. It lies outside
``user-data``, so no agent sees it, and deleting the chat removes it too.
"""

import json
import logging
import re
import shutil
import stat
import time
import uuid
from pathlib import Path
from typing import Any

from vassilflow.sandbox.project_tools import _check_segment, _directory, _plain

logger = logging.getLogger(__name__)

_ENTRY = re.compile(r"\d{13}-[0-9a-f]{8}")
_AREAS = ("workspace", "outputs")
MAX_LISTED = 200


def _store(user_data: Path) -> Path:
    return user_data.parent / "deleted-files"


def segments_of(rel: str) -> list[str]:
    """The parts of a path like ``outputs/report.xlsx``; PermissionError for any other place."""
    segments = rel.split("/")
    for segment in segments:
        _check_segment(segment)
    if len(segments) < 2 or segments[0] not in _AREAS:
        raise PermissionError
    return segments


def put_away(user_data: Path, rel: str) -> str:
    """Move one regular file out of the chat. Returns the ID that brings it back."""
    source = user_data.joinpath(*segments_of(rel))
    _directory(user_data, source.parent)
    info = _plain(source)
    if stat.S_ISDIR(info.st_mode):
        raise IsADirectoryError(rel)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise PermissionError
    now = time.time()
    entry = _store(user_data) / f"{int(now * 1000):013d}-{uuid.uuid4().hex[:8]}"
    entry.mkdir(parents=True)
    try:
        (entry / "info.json").write_text(json.dumps({"path": rel, "size": info.st_size, "deleted_at": now}, ensure_ascii=False), encoding="utf-8", newline="\n")
        source.replace(entry / "content")
    except BaseException:
        shutil.rmtree(entry, ignore_errors=True)
        raise
    return entry.name


def _read(entry: Path) -> dict[str, Any] | None:
    try:
        info = json.loads((entry / "info.json").read_text(encoding="utf-8"))
        segments_of(info["path"])
        if not (entry / "content").is_file():
            return None
        return {"id": entry.name, "path": info["path"], "size": int(info["size"]), "deleted_at": float(info["deleted_at"])}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        logger.warning("A deleted file's note is unreadable: %s", entry.name)
        return None


def list_deleted(user_data: Path) -> list[dict[str, Any]]:
    """The newest deleted files first."""
    store = _store(user_data)
    if not store.is_dir():
        return []
    entries = sorted((entry for entry in store.iterdir() if _ENTRY.fullmatch(entry.name)), key=lambda entry: entry.name, reverse=True)
    return [info for entry in entries[:MAX_LISTED] if (info := _read(entry)) is not None]


def restore(user_data: Path, entry_id: str) -> str:
    """Put a file back where it was. FileExistsError when another file took its place."""
    entry = _store(user_data) / entry_id
    if not _ENTRY.fullmatch(entry_id) or (info := _read(entry)) is None:
        raise FileNotFoundError(entry_id)
    segments = segments_of(info["path"])
    parent = user_data
    for segment in segments[:-1]:
        parent = parent / segment
        parent.mkdir(exist_ok=True)
        if not stat.S_ISDIR(_plain(parent).st_mode):
            raise NotADirectoryError(info["path"])
    target = parent / segments[-1]
    try:
        target.lstat()
    except FileNotFoundError:
        pass
    else:
        raise FileExistsError(info["path"])
    (entry / "content").rename(target)
    shutil.rmtree(entry, ignore_errors=True)
    return info["path"]
