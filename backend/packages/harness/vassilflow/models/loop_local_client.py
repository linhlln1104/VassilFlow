"""One HTTP connection pool per event loop for the model SDKs.

``langchain_openai`` and ``langchain_anthropic`` keep one cached
``httpx.AsyncClient`` per process. Its connections belong to the loop that
opened them, but the lead agent and its subagents call models from different
loops. A request that picks up a connection of the other loop fails and is
retried, or waits for a wake-up that never comes.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Hashable
from functools import lru_cache
from typing import Any

import httpx
from langchain_openai.chat_models import _client_utils
from langchain_openai.chat_models.base import BaseChatOpenAI

_LIMITS = httpx.Limits(max_connections=1000, max_keepalive_connections=100, keepalive_expiry=5.0)


class _NoTransport(httpx.AsyncBaseTransport):
    """Requests go through the loop's own client; this only avoids loading TLS trust twice."""


class LoopLocalAsyncClient(httpx.AsyncClient):
    """Sends each request through a client that only the running event loop uses.

    The SDKs build requests with an absolute URL and an explicit timeout, so one
    instance serves every endpoint and model.
    """

    def __init__(self, make: Callable[[], httpx.AsyncClient]) -> None:
        super().__init__(transport=_NoTransport())
        self._make = make
        self._clients: dict[asyncio.AbstractEventLoop, httpx.AsyncClient] = {}

    async def send(self, request: httpx.Request, **kwargs: Any) -> httpx.Response:
        loop = asyncio.get_running_loop()
        client = self._clients.get(loop)
        if client is None:
            # Building a client reads the TLS trust store from disk.
            client = self._clients.setdefault(loop, await asyncio.to_thread(self._make))
            # A closed loop took its connections with it.
            for old in [other for other in list(self._clients) if other.is_closed()]:
                self._clients.pop(old, None)
        return await client.send(request, **kwargs)

    async def aclose(self) -> None:
        """Close the running loop's connections; the others can only be closed from their own loop."""
        client = self._clients.pop(asyncio.get_running_loop(), None)
        if client is not None:
            await client.aclose()


@lru_cache
def loop_local_client(make: Callable[..., httpx.AsyncClient], *args: Hashable) -> LoopLocalAsyncClient:
    """The process-wide client for ``make(*args)``, so that runs on one loop reuse connections."""
    return LoopLocalAsyncClient(lambda: make(*args))


def _openai_http_client(socket_options: tuple[Any, ...]) -> httpx.AsyncClient:
    if socket_options:
        return httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(socket_options=list(socket_options), limits=_LIMITS), follow_redirects=True)
    # Without a transport of its own httpx follows the proxy environment variables.
    return httpx.AsyncClient(limits=_LIMITS, follow_redirects=True)


def use_loop_local_connections(model: Any) -> None:
    """Take an OpenAI-compatible model off the library's process-wide client.

    A model with a proxy or an HTTP client of its own does not share one.
    """
    if not isinstance(model, BaseChatOpenAI) or getattr(model, "root_async_client", None) is None or model.http_async_client is not None or model.openai_proxy:
        return
    try:
        # Keep the library's choice between TCP keepalive tuning and the proxy environment.
        bypass = _client_utils._should_bypass_socket_options_for_proxy_env(http_socket_options=model.http_socket_options, http_client=model.http_client, http_async_client=None, openai_proxy=None)
        options = () if bypass else _client_utils._resolve_socket_options(model.http_socket_options)
    except (AttributeError, TypeError):
        # Private helpers that another release may rename; the tuning is optional.
        options = tuple(model.http_socket_options or ())
    model.root_async_client = model.root_async_client.copy(http_client=loop_local_client(_openai_http_client, options))
    model.async_client = model.root_async_client.chat.completions
