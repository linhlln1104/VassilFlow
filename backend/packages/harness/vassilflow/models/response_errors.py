"""Structured model response errors shared by providers and middleware."""

from __future__ import annotations

from langchain_core.messages import AIMessage

# Set in ``response_metadata`` when a streamed reply carried tool calls but ended
# without a finish reason. Read by the model length termination detectors.
STREAM_TRUNCATED_METADATA_KEY = "stream_truncated"


class EmptyModelResponseError(RuntimeError):
    """The model completed normally without producing persistent content."""

    code = "EMPTY_RESPONSE"

    def __init__(
        self,
        message: str = "Model returned a completed response with no content",
        *,
        response_message: AIMessage | None = None,
    ) -> None:
        super().__init__(message)
        self.response_message = response_message


class RunawayToolDescriptionError(RuntimeError):
    """A tool progress label grew beyond its bounded display purpose."""

    def __init__(self) -> None:
        super().__init__("Generation stopped because a tool progress description grew too long. No calls from this response were executed.")


# Only these built-ins use "description" solely for an optional progress
# label. A document body, patch or third-party tool can have arbitrary length.
PROGRESS_TOOLS = frozenset({"ls", "glob", "grep", "read_file", "write_file", "str_replace", "bash"})
MAX_PROGRESS_LABEL_CHARS = 1024


def check_progress_labels(message: AIMessage | None) -> None:
    """Also protect non-streaming and already-assembled model responses."""
    for call in getattr(message, "tool_calls", ()) or ():
        if isinstance(call, dict) and isinstance(call.get("name"), str) and call.get("name") in PROGRESS_TOOLS and isinstance(call.get("args"), dict):
            label = call["args"].get("description")
            if isinstance(label, str) and len(label) > MAX_PROGRESS_LABEL_CHARS:
                raise RunawayToolDescriptionError
