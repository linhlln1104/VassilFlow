"""Windows counterparts of the descriptor calls that skill publication needs.

Windows has no ``dir_fd``, so a directory is its path: callers refuse links on
every component first and compare identities again around the write. Directory
entries still reach the disk through :func:`flush_directory`, so the order of
journal, file and rename is the same as on POSIX.
"""

from __future__ import annotations

import os
import stat
import time
from pathlib import Path

from vassilflow.skills.mutations.assets import is_link, resolve_unlinked_ancestors
from vassilflow.utils.host_paths import extended_length_path

_REPLACE_ATTEMPTS = 20
_REPLACE_DELAY_SECONDS = 0.05


def identity(path: Path) -> tuple[int, int]:
    info = os.lstat(path)
    return info.st_dev, info.st_ino


def unlinked_directory(path: Path) -> Path:
    """Return the absolute directory ``path``; a link in any component is refused."""
    return resolve_unlinked_ancestors(path)


def open_plain_file(path: Path, flags: int, mode: int = 0o600) -> int:
    """Open ``path`` in binary mode and refuse a link or a path swapped meanwhile."""
    fd = os.open(path, flags | os.O_BINARY | os.O_NOINHERIT, mode)
    try:
        opened, named = os.fstat(fd), os.lstat(path)
        if is_link(named) or not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino) != (named.st_dev, named.st_ino):
            raise OSError("unsupported file")
        return fd
    except BaseException:
        os.close(fd)
        raise


def flush_directory(path: Path) -> None:
    """Write the directory's entries to disk, like ``fsync`` on a POSIX directory."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.FlushFileBuffers.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    generic_write, share_all, open_existing = 0x40000000, 0x7, 3
    backup_semantics, open_reparse_point = 0x02000000, 0x00200000
    handle = kernel32.CreateFileW(str(extended_length_path(path)), generic_write, share_all, None, open_existing, backup_semantics | open_reparse_point, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if not kernel32.FlushFileBuffers(handle):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel32.CloseHandle(handle)


def replace_file(source: Path, destination: Path) -> None:
    """Replace ``destination``, waiting briefly for a reader that has it open.

    Windows refuses to replace an open file, and a virus scanner or an agent
    reading the skill holds it only for a moment.
    """
    for attempt in range(_REPLACE_ATTEMPTS):
        try:
            os.replace(source, destination)
            return
        except PermissionError:
            if attempt == _REPLACE_ATTEMPTS - 1:
                raise
            time.sleep(_REPLACE_DELAY_SECONDS)
