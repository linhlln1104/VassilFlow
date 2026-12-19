"""Confined file access by path, for hosts without ``dir_fd`` (Windows).

POSIX callers anchor every component with descriptors. Windows has no such
calls, so these helpers refuse links and junctions on each component before the
file opens and compare the same components again afterwards. A path swapped in
between is refused instead of followed.
"""

from __future__ import annotations

import os
import stat
import uuid
from collections.abc import Sequence
from pathlib import Path

_DEVICE_NAMES = frozenset({"con", "prn", "aux", "nul", "conin$", "conout$", *(f"{port}{n}" for port in ("com", "lpt") for n in "123456789¹²³")})


class ConfinedPathError(ValueError):
    """The path is a link, is not a plain file, or is unavailable."""


class ConfinedFileChangedError(ValueError):
    """The file or one of its directories changed during access."""


def check_confined_names(parts: Sequence[str]) -> None:
    """Raise ``ConfinedPathError`` for names that Windows would resolve elsewhere."""
    if not parts:
        raise ConfinedPathError("A file path is required")
    for part in parts:
        # Backslashes, drives, streams, devices and trailing dots or spaces all
        # make Windows open a different file than the name says.
        if not part or part in (".", "..") or part[-1] in ". " or any(c in '\\/:*?"<>|' or ord(c) < 32 for c in part) or part.split(".")[0].rstrip().casefold() in _DEVICE_NAMES:
            raise ConfinedPathError("The file name is not safe on this platform")


def _identities(root: Path, parts: Sequence[str]) -> list[tuple[int, int]]:
    current, found = root, []
    for part in parts:
        current = current / part
        metadata = os.lstat(current)
        if stat.S_ISLNK(metadata.st_mode) or current.is_junction():
            raise ConfinedPathError("The path must not contain links")
        found.append((metadata.st_dev, metadata.st_ino))
    return found


def read_confined_file(root: Path, parts: Sequence[str], *, max_bytes: int) -> bytes:
    """Return the bytes of the regular file at ``parts`` below the trusted ``root``."""
    check_confined_names(parts)
    try:
        expected = _identities(root, parts)
        with open(root.joinpath(*parts), "rb") as source:
            before = os.fstat(source.fileno())
            if (before.st_dev, before.st_ino) != expected[-1]:
                raise ConfinedFileChangedError("The file changed during capture")
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > max_bytes:
                raise ConfinedPathError("The file must be regular, unlinked and within the size limit")
            content = source.read(max_bytes + 1)
            after = os.fstat(source.fileno())
            if len(content) > max_bytes or (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns) or _identities(root, parts) != expected:
                raise ConfinedFileChangedError("The file changed during capture")
            return content
    except OSError as exc:
        raise ConfinedPathError("The file is unavailable") from exc


def write_new_confined_file(root: Path, parts: Sequence[str], content: bytes) -> None:
    """Publish ``content`` at ``parts`` below the trusted ``root``.

    Missing directories are created. An existing destination is kept and raises
    ``FileExistsError``; the file appears under its name only when complete.
    """
    check_confined_names(parts)
    directory = root
    for part in parts[:-1]:
        directory = directory / part
        directory.mkdir(exist_ok=True)
        # Check before descending, so nothing is created behind a link.
        if directory.is_symlink() or directory.is_junction():
            raise ConfinedPathError("The path must not contain links")
    expected = _identities(root, parts[:-1])
    temporary = directory / f".confined-{uuid.uuid4().hex}.part"
    try:
        with open(temporary, "xb") as target:
            target.write(content)
            target.flush()
            os.fsync(target.fileno())
        if _identities(root, parts[:-1]) != expected:
            raise ConfinedFileChangedError("The destination changed during publication")
        if os.name == "nt":
            # Windows refuses to rename over an existing file.
            os.rename(temporary, directory / parts[-1])
        else:
            os.link(temporary, directory / parts[-1], follow_symlinks=False)
    finally:
        temporary.unlink(missing_ok=True)
