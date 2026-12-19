"""Compatibility shim: the warm-pool lifecycle mixin now lives in ``vassilflow.sandbox.warm_pool``."""

from vassilflow.sandbox.warm_pool import DEFAULT_IDLE_TIMEOUT as DEFAULT_IDLE_TIMEOUT
from vassilflow.sandbox.warm_pool import DEFAULT_REPLICAS as DEFAULT_REPLICAS
from vassilflow.sandbox.warm_pool import IDLE_CHECK_INTERVAL as IDLE_CHECK_INTERVAL
from vassilflow.sandbox.warm_pool import WarmPoolLifecycleMixin as WarmPoolLifecycleMixin

__all__ = [
    "DEFAULT_IDLE_TIMEOUT",
    "DEFAULT_REPLICAS",
    "IDLE_CHECK_INTERVAL",
    "WarmPoolLifecycleMixin",
]
