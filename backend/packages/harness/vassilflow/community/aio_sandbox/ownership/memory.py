"""Compatibility shim: the memory ownership store now lives in ``vassilflow.sandbox.ownership.memory``."""

from vassilflow.sandbox.ownership.base import RenewOutcome as RenewOutcome
from vassilflow.sandbox.ownership.base import SandboxOwnershipStore as SandboxOwnershipStore
from vassilflow.sandbox.ownership.memory import MemoryOwnershipStore as MemoryOwnershipStore

__all__ = [
    "MemoryOwnershipStore",
    "RenewOutcome",
    "SandboxOwnershipStore",
]
