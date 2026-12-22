"""Read HTTP evidence from a recorded ``curl`` command and its output.

The Gateway sends no request of its own: a URL in a criterion is model-supplied
text, and requesting it from the Gateway host would reach networks the sandbox
cannot. The evidence is a request the subagent already made.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit, urlunsplit

_STATUS_LINE_RE = re.compile(r"\s*HTTP/\d(?:\.\d)?[ \t]+([2-5]\d\d)\b")
_STATUS_ONLY_RE = re.compile(r"\s*([1-5]\d\d)\s*")
_STATUS_FORMATS = frozenset({"%{http_code}", "%{response_code}", "%{http_code}\\n", "%{response_code}\\n"})
_FLAGS = frozenset({"-s", "--silent", "-S", "--show-error", "-k", "--insecure", "--compressed", "-4", "-6", "--http1.1", "--http2", "-N", "--no-buffer"})
_VALUE_OPTIONS = frozenset({"-H", "--header", "-A", "--user-agent", "-b", "--cookie", "-u", "--user", "-m", "--max-time", "--connect-timeout", "-e", "--referer"})
_BODY_OPTIONS = frozenset({"-d", "--data", "--data-raw", "--data-binary", "--data-urlencode", "--data-ascii", "--json", "-F", "--form", "--form-string"})


def summarize_http_status(output: str) -> int | None:
    """Return the status an output reports in its first line, or as its whole text."""
    match = _STATUS_LINE_RE.match(output) or _STATUS_ONLY_RE.fullmatch(output)
    return int(match.group(1)) if match else None


def normalize_url(url: str) -> str | None:
    """Return a comparable form of an absolute HTTP URL."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname or "@" in parts.netloc:
        return None
    host = parts.hostname.lower()
    host = f"[{host}]" if ":" in host else host
    if port is not None and port != {"http": 80, "https": 443}[parts.scheme.lower()]:
        host = f"{host}:{port}"
    return urlunsplit((parts.scheme.lower(), host, parts.path or "/", parts.query, ""))


def _split_short_options(token: str) -> list[str]:
    """Split ``-sSi`` into its flags; a cluster that ends in a value option keeps it last (``-sX``)."""
    if len(token) > 2 and token[0] == "-" and token[1] != "-":
        if token[1] in "XHdowmubAeF":  # ``-XPOST``: the rest is the value.
            return [token[:2], token[2:]]
        return [f"-{token[1]}", *_split_short_options(f"-{token[2:]}")]
    return [token]


def curl_request(tokens: list[str]) -> tuple[str, str, bool] | None:
    """Return ``(method, url, shows_status)`` for one simple curl invocation, else ``None``.

    ``shows_status`` says that the output begins with the response's status line
    or consists of the status code. An option that can change where the request
    goes, repeat it or follow a redirect makes the invocation unusable.
    """
    if not tokens or tokens[0] not in ("curl", "curl.exe", "/usr/bin/curl"):
        return None
    method: str | None = None
    has_body = include = head = discard = code_only = False
    urls: list[str] = []
    pending = [part for token in tokens[1:] for part in ([token] if token.startswith("--") or not token.startswith("-") else _split_short_options(token))]
    index = 0
    while index < len(pending):
        token = pending[index]
        index += 1
        value: str | None = None
        if token.startswith("--") and "=" in token:
            token, _, value = token.partition("=")
        if not token.startswith("-") or token == "-":
            urls.append(token)
            continue
        if token in _FLAGS:
            continue
        if token in ("-i", "--include"):
            include = True
            continue
        if token in ("-I", "--head"):
            head = True
            continue
        if value is None:
            if index >= len(pending):
                return None
            value = pending[index]
            index += 1
        if token in ("-X", "--request"):
            method = value.upper()
        elif token in _BODY_OPTIONS:
            has_body = True
        elif token in ("-o", "--output"):
            discard = value in ("/dev/null", "NUL", "nul")
            if not discard:
                return None
        elif token in ("-w", "--write-out"):
            code_only = value in _STATUS_FORMATS
            if not code_only:
                return None
        elif token == "--url":
            urls.append(value)
        elif token not in _VALUE_OPTIONS:
            return None
    if len(urls) != 1 or code_only != discard:
        return None
    url = normalize_url(urls[0])
    if url is None:
        return None
    return method or ("HEAD" if head else "POST" if has_body else "GET"), url, code_only or include or head
