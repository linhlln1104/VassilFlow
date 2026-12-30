"""Pluggable memory for VassilFlow.

The shared, backend-agnostic core: the :class:`MemoryManager` contract, the
:func:`get_memory_manager` singleton factory, and :func:`reset_memory_manager`.
Backends live under :mod:`backends` (each self-contained, exposing
``MANAGER_CLASS``); the default VassilMem backend's functional modules live in
``backends/vassilmem/core/``. Swap backend = drop a ``backends/<name>/`` folder +
set ``MemoryConfig.manager_class`` -- nothing else in vassilflow changes.

VassilMem-private symbols (``format_memory_for_injection``, ``get_memory_data``,
``MemoryUpdater``, ``FileMemoryStorage``, ...) are NOT re-exported here -- import
them directly from ``vassilflow.agents.memory.backends.vassilmem.vassilmem.core.*``.
"""

from vassilflow.agents.memory.manager import (
    MemoryConflictError,
    MemoryCorruptionError,
    MemoryDuplicateFactIdError,
    MemoryManager,
    MemoryManagerError,
    MemoryReadError,
    get_memory_manager,
    memory_read_failures_are_fatal,
    reset_memory_manager,
)

__all__ = [
    "MemoryManager",
    "MemoryManagerError",
    "MemoryReadError",
    "MemoryConflictError",
    "MemoryCorruptionError",
    "MemoryDuplicateFactIdError",
    "get_memory_manager",
    "memory_read_failures_are_fatal",
    "reset_memory_manager",
]
