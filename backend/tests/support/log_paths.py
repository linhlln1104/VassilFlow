"""How a host path appears in a log line that formats an ``OSError``."""

from pathlib import Path


def logged_path(path: Path) -> str:
    """``str(OSError)`` shows the ``repr`` of the file name, which doubles Windows backslashes."""
    return repr(str(path))[1:-1]
