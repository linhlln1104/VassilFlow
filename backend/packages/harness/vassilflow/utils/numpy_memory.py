"""Load NumPy without the memory that its maths library reserves for every core."""

from __future__ import annotations

import importlib.util
import os
import sys

_THREADS = "OPENBLAS_NUM_THREADS"


def import_numpy_lean() -> None:
    """Import NumPy, if installed, with one OpenBLAS thread.

    OpenBLAS reserves about 32 MB for each thread when it loads: over 600 MB on a
    20-core machine, on Windows charged in full to the system's commit limit. The
    process only needs NumPy because ``sqlite_vec`` imports it, and vector search
    is as fast with one thread. Call this before a library that imports NumPy;
    once NumPy is loaded the count is fixed and the call does nothing.

    An operator's own thread setting wins. The variable is removed again, so
    commands that the agent starts keep their full speed.
    """
    if "numpy" in sys.modules or any(os.environ.get(name) for name in (_THREADS, "OMP_NUM_THREADS")):
        return
    if importlib.util.find_spec("numpy") is None:
        return
    os.environ[_THREADS] = "1"
    try:
        import numpy  # noqa: F401
    except ImportError:
        pass
    finally:
        os.environ.pop(_THREADS, None)
