"""OpenAI-compatible adapters that preserve structured response failures."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from typing import Any

from langchain_core.language_models import LanguageModelInput
from langchain_core.messages import AIMessageChunk
from langchain_core.outputs import ChatGenerationChunk, ChatResult
from langchain_openai import ChatOpenAI

from vassilflow.models.response_errors import MAX_PROGRESS_LABEL_CHARS, PROGRESS_TOOLS, STREAM_TRUNCATED_METADATA_KEY, EmptyModelResponseError, RunawayToolDescriptionError


class OpenAIEmptyChoicesMixin:
    """Raise a typed error before LangChain indexes an empty choices list."""

    def _create_chat_result(self, response: Any, generation_info: dict | None = None) -> ChatResult:
        choices = response.get("choices") if isinstance(response, dict) else getattr(response, "choices", None)
        if isinstance(choices, (list, tuple)) and not choices:
            raise EmptyModelResponseError("Model returned an HTTP-success response with an empty choices list")
        return super()._create_chat_result(response, generation_info=generation_info)


class _ProgressLabel:
    """Scan fragmented JSON once, retaining only the current top-level key."""

    def __init__(self) -> None:
        self.depth = 0
        self.string = False
        self.escaped = False
        self.unicode_digits: str | None = None
        self.key = ""
        self.reading_key = False
        self.expect_key = False
        self.label = False
        self.size = 0

    def feed(self, fragment: str) -> None:
        for char in fragment:
            if self.string:
                if self.unicode_digits is not None:
                    self.unicode_digits += char
                    if len(self.unicode_digits) < 4:
                        continue
                    try:
                        char = chr(int(self.unicode_digits, 16))
                    except ValueError:
                        # Leave malformed escapes to the provider parser.
                        char = "?"
                    self.unicode_digits = None
                elif self.escaped:
                    self.escaped = False
                    if char == "u":
                        self.unicode_digits = ""
                        continue
                elif char == "\\":
                    self.escaped = True
                    continue
                elif char == '"':
                    self.string = False
                    self.label = False
                    self.expect_key = False
                    continue
                if self.reading_key and len(self.key) <= len("description"):
                    self.key += char
                if self.label:
                    self.size += 1
                    if self.size > MAX_PROGRESS_LABEL_CHARS:
                        raise RunawayToolDescriptionError
            elif char == '"':
                self.string = True
                self.reading_key = self.depth == 1 and self.expect_key
                self.label = self.depth == 1 and not self.reading_key and self.key == "description"
                if self.reading_key:
                    self.key = ""
                self.size = 0
            elif char in "{[":
                self.depth += 1
                self.expect_key = self.depth == 1 and char == "{"
            elif char in "}]":
                self.depth -= 1
            elif char == "," and self.depth == 1:
                self.expect_key = True


class _StreamEndTracker:
    """Track whether a streamed reply carried tool calls and whether it finished."""

    def __init__(self) -> None:
        self.saw_tool_call = False
        self.saw_finish_reason = False
        self.labels: dict[int, _ProgressLabel] = {}

    def observe(self, chunk: ChatGenerationChunk) -> None:
        message = chunk.message
        if getattr(message, "tool_call_chunks", None):
            self.saw_tool_call = True
            for part in message.tool_call_chunks:
                index = part.get("index")
                if index is None:
                    index = 0
                if not isinstance(index, int):
                    continue
                name = part.get("name")
                if isinstance(name, str) and name in PROGRESS_TOOLS and index not in self.labels:
                    self.labels[index] = _ProgressLabel()
                if index in self.labels and isinstance(part.get("args"), str):
                    self.labels[index].feed(part["args"])
        for metadata in (chunk.generation_info, getattr(message, "response_metadata", None)):
            if not isinstance(metadata, dict):
                continue
            # Chat Completions ends a reply with ``finish_reason``; the Responses
            # API ends it with a terminal event (``response.completed`` /
            # ``response.incomplete``) that LangChain surfaces as ``status``.
            if metadata.get("finish_reason") or metadata.get("status"):
                self.saw_finish_reason = True

    def marker(self) -> ChatGenerationChunk | None:
        if not self.saw_tool_call or self.saw_finish_reason:
            return None
        return ChatGenerationChunk(message=AIMessageChunk(content="", response_metadata={STREAM_TRUNCATED_METADATA_KEY: True}))


class OpenAIStreamTruncationMixin:
    """Mark a streamed reply that ended mid tool call.

    OpenAI-compatible streams close a reply with a chunk that carries
    ``finish_reason`` (Chat Completions) or with a terminal ``response.*`` event
    (Responses API). If the body ends without either (dropped connection, proxy
    timeout, provider crash), the SDK ends iteration silently and LangChain
    completes the partial tool-call JSON while merging the chunks, so the
    truncated call looks complete once it reaches graph state. The marker is
    added here, where the stream is consumed, and
    ``ModelLengthFinishReasonMiddleware`` then drops the tool calls instead of
    running them with partial arguments. See linhlln1104/VassilFlow#8900.
    """

    def _stream(self, *args: Any, **kwargs: Any) -> Iterator[ChatGenerationChunk]:
        tracker = _StreamEndTracker()
        stream = super()._stream(*args, **kwargs)
        try:
            for chunk in stream:
                tracker.observe(chunk)
                yield chunk
        finally:
            if close := getattr(stream, "close", None):
                close()
        if (marker := tracker.marker()) is not None:
            yield marker

    async def _astream(self, *args: Any, **kwargs: Any) -> AsyncIterator[ChatGenerationChunk]:
        tracker = _StreamEndTracker()
        stream = super()._astream(*args, **kwargs)
        try:
            async for chunk in stream:
                tracker.observe(chunk)
                yield chunk
        finally:
            if close := getattr(stream, "aclose", None):
                await close()
        if (marker := tracker.marker()) is not None:
            yield marker


def _openai_tool_schema(tool: Any) -> Any:
    """Keep the edit-mode constraint local on endpoints that reject root oneOf (#9434)."""
    if not isinstance(tool, dict) or tool.get("type") != "function":
        return tool
    # Chat Completions nests the declaration, Responses sends it inline.
    function = tool.get("function", tool)
    if not isinstance(function, dict) or function.get("name") != "str_replace":
        return tool
    params = function.get("parameters")
    if not isinstance(params, dict) or params.get("type") != "object" or "oneOf" not in params:
        return tool
    properties = params.get("properties")
    if not isinstance(properties, dict) or not {"path", "old_str", "new_str", "edits"} <= properties.keys():
        return tool

    # The caller may reuse the schema for approval or another provider. The
    # sandbox still validates the single-edit and batch forms at execution.
    declaration = {**function, "parameters": {key: value for key, value in params.items() if key != "oneOf"}}
    return declaration if function is tool else {**tool, "function": declaration}


class GuardedChatOpenAI(OpenAIEmptyChoicesMixin, OpenAIStreamTruncationMixin, ChatOpenAI):
    """ChatOpenAI with typed handling for empty choices and truncated tool-call streams."""

    def _get_request_payload(self, input_: LanguageModelInput, *, stop: list[str] | None = None, **kwargs: Any) -> dict:
        payload = super()._get_request_payload(input_, stop=stop, **kwargs)
        if tools := payload.get("tools"):
            payload["tools"] = [_openai_tool_schema(tool) for tool in tools]
        return payload
