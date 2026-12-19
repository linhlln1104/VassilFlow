"""Compatibility shim: the ownership contract now lives in ``vassilflow.sandbox.ownership.base``."""

from vassilflow.sandbox.ownership.base import OwnershipBackendError as OwnershipBackendError
from vassilflow.sandbox.ownership.base import RenewOutcome as RenewOutcome
from vassilflow.sandbox.ownership.base import SandboxOwnershipStore as SandboxOwnershipStore

__all__ = [
    "OwnershipBackendError",
    "RenewOutcome",
    "SandboxOwnershipStore",
]
