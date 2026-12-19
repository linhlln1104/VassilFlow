"""Compatibility shim: the ownership factory now lives in ``vassilflow.sandbox.ownership.factory``."""

from vassilflow.config.sandbox_config import SandboxOwnershipConfig as SandboxOwnershipConfig
from vassilflow.config.stream_bridge_config import StreamBridgeConfig as StreamBridgeConfig
from vassilflow.sandbox.ownership.base import SandboxOwnershipStore as SandboxOwnershipStore
from vassilflow.sandbox.ownership.factory import compute_lease_ttl as compute_lease_ttl
from vassilflow.sandbox.ownership.factory import generate_owner_id as generate_owner_id
from vassilflow.sandbox.ownership.factory import make_sandbox_ownership_store as make_sandbox_ownership_store
from vassilflow.sandbox.ownership.factory import resolve_ownership_config as resolve_ownership_config
from vassilflow.sandbox.ownership.factory import resolve_ownership_redis_url as resolve_ownership_redis_url

__all__ = [
    "SandboxOwnershipConfig",
    "SandboxOwnershipStore",
    "StreamBridgeConfig",
    "compute_lease_ttl",
    "generate_owner_id",
    "make_sandbox_ownership_store",
    "resolve_ownership_config",
    "resolve_ownership_redis_url",
]
