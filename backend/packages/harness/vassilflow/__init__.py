"""VassilFlow agent harness package."""

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .agents import Next, Prev, RuntimeFeatures, create_vassilflow_agent, make_lead_agent
    from .client import StreamEvent, VassilFlowClient

__all__ = [
    "Next",
    "Prev",
    "RuntimeFeatures",
    "StreamEvent",
    "VassilFlowClient",
    "create_vassilflow_agent",
    "make_lead_agent",
]


def __getattr__(name: str) -> Any:
    # Importing a light submodule must not load the whole agent stack.
    if name not in __all__:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(".client" if name in {"StreamEvent", "VassilFlowClient"} else ".agents", __name__), name)
    globals()[name] = value
    return value
