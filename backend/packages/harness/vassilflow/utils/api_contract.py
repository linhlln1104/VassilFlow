"""Compare the API calls in frontend code with the routes a backend declares.

Everything here is static and pure: no file IO, and no project code is imported
or run. Routes come from an OpenAPI document or from FastAPI source files read
with ``ast``; calls come from a small JavaScript scanner.

The comparison reports a mismatch only when both sides are certain, because a
wrong "this route does not exist" makes a model break working code. Everything
else is *unresolved*: a path whose first segment belongs to no known route
(another service, a page address), a call through a function that is not known
to send requests, a path built from too many variables, or any call when the
route table itself is incomplete.
"""

from __future__ import annotations

import ast
import posixpath
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import urlsplit

HTTP_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})
FRONTEND_SUFFIXES = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".html", ".htm")
#: A path segment that stands for a value: ``{id}`` in a route, a variable in a call.
PARAM = "{}"
#: The rest of a path, however many segments: ``{file:path}`` in a route.
REST = "{*}"

_MAX_CALLS = 500
#: Larger scripts are bundles, not source somebody just wrote.
_MAX_SCRIPT_CHARS = 1_000_000
_MAX_ARGUMENTS_CHARS = 4000
#: Leading segments that name the API rather than a resource. Frontends often
#: keep them in a base URL, and backends often read them from settings.
_BASE_SEGMENT_RE = re.compile(r"^(?:api|rest|v\d+)$", re.IGNORECASE)


@dataclass(frozen=True)
class Route:
    method: str
    segments: tuple[str, ...]


@dataclass
class RouteTable:
    routes: list[Route] = field(default_factory=list)
    #: Routes that may exist but whose full path is unknown. They excuse a call; they never prove a mismatch.
    loose: list[Route] = field(default_factory=list)
    complete: bool = True

    @property
    def resources(self) -> set[str]:
        return {route.segments[0] for route in self.routes if route.segments and route.segments[0] not in (PARAM, REST)}

    def under(self, path: str, limit: int = 8) -> list[str]:
        """List the known routes that share the first segment of ``path``, to show next to a mismatch."""
        first = _segments(path)[:1]
        found = dict.fromkeys(f"{route.method} /{'/'.join(route.segments)}" for route in self.routes if first and route.segments[:1] == first)
        return list(found)[:limit]


@dataclass(frozen=True)
class ApiCall:
    method: str | None
    path: str
    line: int
    #: The function that receives the path, such as ``Api.get``.
    caller: str
    #: The caller's own name says it sends requests.
    known_client: bool


@dataclass(frozen=True)
class Finding:
    call: ApiCall
    result: Literal["ok", "unknown_path", "wrong_method", "unresolved"]


def _segments(path: str) -> tuple[str, ...]:
    parts = [REST if part.endswith(":path}") else PARAM if "{" in part else part for part in path.split("/") if part]
    while parts and _BASE_SEGMENT_RE.match(parts[0]):
        parts.pop(0)
    return tuple(parts)


# -- routes --------------------------------------------------------------------


def openapi_routes(document: Any) -> RouteTable | None:
    """Read the routes of a parsed OpenAPI or Swagger document."""
    if not isinstance(document, Mapping) or not ("openapi" in document or "swagger" in document):
        return None
    paths = document.get("paths")
    if not isinstance(paths, Mapping):
        return None
    table = RouteTable()
    for path, operations in paths.items():
        if not isinstance(path, str) or not isinstance(operations, Mapping):
            continue
        if "$ref" in operations:
            table.complete = False
        table.routes.extend(Route(method.upper(), _segments(path)) for method in operations if isinstance(method, str) and method.upper() in HTTP_METHODS)
    return table if table.routes else None


@dataclass
class _Router:
    prefix: str | None  # None: computed at run time
    is_app: bool
    routes: list[tuple[str, str]] = field(default_factory=list)
    includes: list[tuple[str | None, tuple[str, str] | None]] = field(default_factory=list)


def _literal(node: ast.expr | None) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _keyword(call: ast.Call, name: str) -> ast.expr | None:
    return next((item.value for item in call.keywords if item.arg == name), None)


def _prefix(call: ast.Call) -> str | None:
    node = _keyword(call, "prefix")
    if any(item.arg is None for item in call.keywords):  # **kwargs may carry a prefix
        return None
    return "" if node is None else _literal(node)


def _dotted(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        owner = _dotted(node.value)
        return f"{owner}.{node.attr}" if owner else None
    return None


class _FastApiModule:
    def __init__(self, path: str, tree: ast.Module) -> None:
        self.path = path
        self.routers: dict[str, _Router] = {}
        self.imports: dict[str, tuple[str, str | None]] = {}
        self.complete = True
        package = posixpath.dirname(path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.imports[alias.asname or alias.name] = (alias.name.replace(".", "/"), None)
            elif isinstance(node, ast.ImportFrom):
                base = (node.module or "").replace(".", "/")
                if node.level:
                    owner = package
                    for _ in range(node.level - 1):
                        owner = posixpath.dirname(owner)
                    base = posixpath.join("/", owner, base).rstrip("/")
                for alias in node.names:
                    self.imports[alias.asname or alias.name] = (base, alias.name)
            elif isinstance(node, ast.Assign | ast.AnnAssign) and isinstance(node.value, ast.Call):
                kind = (_dotted(node.value.func) or "").rsplit(".", 1)[-1]
                if kind in ("APIRouter", "FastAPI"):
                    for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                        name = _dotted(target)
                        if name:
                            self.routers[name] = _Router(prefix=_prefix(node.value) if kind == "APIRouter" else "", is_app=kind == "FastAPI")
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                for decorator in node.decorator_list:
                    if isinstance(decorator, ast.Call):
                        self._route(decorator)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                owner = self.routers.get(_dotted(node.func.value) or "")
                if node.func.attr == "include_router":
                    target = _dotted(node.args[0]) if node.args else _dotted(_keyword(node, "router")) if _keyword(node, "router") else None
                    if owner is None or target is None:
                        self.complete = False
                    else:
                        owner.includes.append((_prefix(node), (self.path, target)))
                elif node.func.attr == "add_api_route":
                    self._route(node)
                elif node.func.attr == "add_route":
                    self.complete = False
                elif node.func.attr == "mount" and (owner is not None or (_literal(node.args[0]) if node.args else None) is not None):
                    # Only a static file mount is known to add no API route.
                    mounted = node.args[1] if len(node.args) > 1 else _keyword(node, "app")
                    if not (isinstance(mounted, ast.Call) and (_dotted(mounted.func) or "").endswith("StaticFiles")):
                        self.complete = False

    def _route(self, call: ast.Call) -> None:
        if not isinstance(call.func, ast.Attribute):
            return
        owner = self.routers.get(_dotted(call.func.value) or "")
        verb = call.func.attr
        if verb.upper() not in HTTP_METHODS and verb not in ("api_route", "add_api_route", "route"):
            return
        path = _literal(call.args[0] if call.args else _keyword(call, "path"))
        if owner is None:
            # A route on an application object from another file, or of another framework.
            self.complete = self.complete and not (path is not None and path.startswith("/")) and verb != "add_api_route"
            return
        methods = [verb.upper()]
        if verb.upper() not in HTTP_METHODS:
            node = _keyword(call, "methods")
            methods = [value.upper() for value in map(_literal, node.elts) if value] if isinstance(node, ast.List | ast.Tuple | ast.Set) else ["GET"] if node is None else []
        if path is None or not methods:
            self.complete = False
            return
        owner.routes.extend((method, path) for method in methods)


def fastapi_routes(sources: Mapping[str, str]) -> RouteTable | None:
    """Read the routes of FastAPI source files, keyed by path.

    ``include_router`` is followed across files. A prefix that is computed at
    run time (``prefix=settings.api_prefix``) is treated as a base path in front
    of the routes behind it.
    """
    modules: dict[str, _FastApiModule] = {}
    table = RouteTable()
    for path, source in sources.items():
        key = posixpath.normpath(path.replace("\\", "/"))
        try:
            modules[key] = _FastApiModule(key, ast.parse(source))
        except (SyntaxError, ValueError, RecursionError):
            table.complete = False
    if not any(module.routers for module in modules.values()):
        return None
    table.complete = table.complete and all(module.complete for module in modules.values())

    def locate(module_path: str) -> str | None:
        wanted = module_path.strip("/")
        found = [key for key in modules if any(f"/{key.strip('/')}".endswith(f"/{wanted}{ending}") for ending in (".py", "/__init__.py"))]
        return found[0] if len(found) == 1 else None

    def resolve(owner: str, name: str, depth: int = 0) -> tuple[str, str] | None:
        module = modules.get(owner)
        if module is None or depth > 8:
            return None
        if name in module.routers:
            return owner, name
        # ``import app.users`` binds the dotted name; match the longest import.
        bound = next((key for key in sorted(module.imports, key=len, reverse=True) if name == key or name.startswith(f"{key}.")), None)
        if bound is None:
            return None
        base, attribute = module.imports[bound]
        rest = name[len(bound) :].lstrip(".")
        if attribute is not None:
            submodule = locate(f"{base}/{attribute}")
            if submodule is not None and rest:
                return resolve(submodule, rest, depth + 1)
            target = locate(base)
            return resolve(target, f"{attribute}.{rest}" if rest else attribute, depth + 1) if target else None
        target = locate(base)
        return resolve(target, rest, depth + 1) if target and rest else None

    reached: set[tuple[str, str]] = set()

    def visit(node: tuple[str, str], prefix: str, dynamic: bool, trail: frozenset[tuple[str, str]]) -> None:
        if node in trail:
            return
        reached.add(node)
        router = modules[node[0]].routers[node[1]]
        if router.prefix is None:
            prefix, dynamic = "", True
        else:
            prefix += router.prefix
        for method, path in router.routes:
            segments = _segments(prefix + path)
            if dynamic and (not segments or segments[0] in (PARAM, REST)):
                # The first segment of the real path is unknown, so no call can be ruled out.
                table.complete = False
            table.routes.append(Route(method, segments))
        for include_prefix, target in router.includes:
            child = resolve(*target) if target else None
            if child is None:
                table.complete = False
            elif include_prefix is None:
                visit(child, "", True, trail | {node})
            else:
                visit(child, prefix + include_prefix, dynamic, trail | {node})

    nodes = [(path, name) for path, module in modules.items() for name in module.routers]
    apps = [node for node in nodes if modules[node[0]].routers[node[1]].is_app]
    for node in apps:
        visit(node, "", False, frozenset())
    if not apps:
        # Without the application nobody knows which prefix each router gets.
        table.complete = False
    for node in nodes:
        if node not in reached:
            router = modules[node[0]].routers[node[1]]
            table.loose.extend(Route(method, _segments((router.prefix or "") + path)) for method, path in router.routes)
    return table


# -- calls ---------------------------------------------------------------------

_CALLEE_RE = re.compile(r"([^\W\d][\w$]*(?:\??\.[^\W\d][\w$]*)*)\s*(?:<[^<>()]*>)?\s*$")
_CLIENT_WORD_RE = re.compile(r"api|fetch|request|ajax|axios|http|client", re.IGNORECASE)
_VERBS = {
    "get": "GET",
    "getjson": "GET",
    "post": "POST",
    "postjson": "POST",
    "put": "PUT",
    "patch": "PATCH",
    "delete": "DELETE",
    "del": "DELETE",
    "head": "HEAD",
}
#: Functions that take a path but do not send it: string work, page navigation, server-side route declarations.
_NOT_REQUESTS = frozenset(
    "split join includes startswith endswith indexof lastindexof replace replaceall match test search concat push navigate redirect "
    "goto assign open route use on off addeventlistener queryselector queryselectorall getelementbyid log warn error info debug "
    "setitem getitem removeitem require import if for while switch return resolve url".split()
)
#: Objects whose ``get`` or ``delete`` takes a key, which may well be a request path.
_KEYED_STORE_RE = re.compile(r"cache|map|store|storage|param|header|registry|queries", re.IGNORECASE)
_SERVER_SCRIPT_RE = re.compile(r"\b(?:express|fastify|restify)\s*\(|\bnew\s+(?:Hono|Koa|KoaRouter|Router)\b|\bexpress\.Router\b")
_REGEX_PRECEDERS = frozenset("(,=:[!&|?{};+-*%~^<>\n")
_METHOD_OPTION_RE = re.compile(r"\b(?:method|type)\s*:\s*(?:(?P<q>[\"'`])(?P<verb>[A-Za-z]+)(?P=q)|(?P<other>[^\s,}]))")
_URL_OPTION_RE = re.compile(r"\burl\s*:\s*")
_SCRIPT_RE = re.compile(r"<script\b[^>]*>(.*?)</script>", re.IGNORECASE | re.DOTALL)
_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "0.0.0.0", "::1"})


def _skip_string(source: str, index: int) -> int:
    quote = source[index]
    index += 1
    while index < len(source):
        char = source[index]
        if char == "\\":
            index += 2
            continue
        if char == quote:
            return index + 1
        if char == "\n":  # Not a string after all, for example an apostrophe in markup text.
            return index
        index += 1
    return index


def _read_template(source: str, index: int) -> tuple[str, int]:
    """Return a template literal with every substitution as ``{}``, and the index after it."""
    text: list[str] = []
    index += 1
    while index < len(source):
        char = source[index]
        if char == "\\":
            text.append(source[index + 1 : index + 2])
            index += 2
        elif char == "`":
            return "".join(text), index + 1
        elif source.startswith("${", index):
            text.append(PARAM)
            index = _skip_until(source, index + 2, "}") + 1
        else:
            text.append(char)
            index += 1
    return "".join(text), index


def _skip_regex(source: str, index: int) -> int:
    in_class = False
    position = index + 1
    while position < len(source) and source[position] != "\n":
        char = source[position]
        if char == "\\":
            position += 1
        elif char == "[":
            in_class = True
        elif char == "]":
            in_class = False
        elif char == "/" and not in_class:
            return position + 1
        position += 1
    return index + 1


def _skip_token(source: str, index: int) -> int:
    """Return the index after the comment, string, template, regex or character at ``index``."""
    char = source[index]
    if source.startswith("//", index):
        end = source.find("\n", index)
        return len(source) if end < 0 else end
    if source.startswith("/*", index):
        end = source.find("*/", index + 2)
        return len(source) if end < 0 else end + 2
    if char in "\"'":
        return _skip_string(source, index)
    if char == "`":
        return _read_template(source, index)[1]
    if char == "/":
        before = source[max(0, index - 40) : index].rstrip(" \t")
        if not before or before[-1] in _REGEX_PRECEDERS or before.endswith("return"):
            return _skip_regex(source, index)
    return index + 1


def _skip_until(source: str, index: int, stops: str) -> int:
    """Return the index of the first character of ``stops`` outside nested brackets, strings and comments.

    The scan is bounded, because nested callbacks would otherwise be read once per level.
    """
    depth = 0
    limit = min(len(source), index + _MAX_ARGUMENTS_CHARS)
    while index < limit:
        char = source[index]
        if depth == 0 and char in stops:
            return index
        if char in "([{":
            depth += 1
        elif char in ")]}":
            if depth == 0:
                return index
            depth -= 1
        index = _skip_token(source, index)
    return index


def _skip_space(source: str, index: int) -> int:
    while index < len(source):
        if source[index].isspace():
            index += 1
        elif source.startswith(("//", "/*"), index):
            index = _skip_token(source, index)
        else:
            break
    return index


def _read_text(source: str, index: int) -> tuple[str | None, int]:
    """Read a string expression (literals, templates and ``+``); values become ``{}``."""
    parts: list[str] = []
    literal = False
    while True:
        index = _skip_space(source, index)
        if index >= len(source):
            return None, index
        char = source[index]
        if char in "\"'":
            end = _skip_string(source, index)
            parts.append(re.sub(r"\\(.)", r"\1", source[index + 1 : end - 1]))
            literal = True
            index = _skip_space(source, end)
            if index < len(source) and source[index] not in "+,)}]":
                return None, _skip_until(source, index, ",")  # ``"/a".concat(x)``, a ternary, ...
        elif char == "`":
            text, end = _read_template(source, index)
            parts.append(text)
            literal = True
            index = _skip_space(source, end)
            if index < len(source) and source[index] not in "+,)}]":
                return None, _skip_until(source, index, ",")
        else:
            end = _skip_until(source, index, "+,")
            if end == index:
                return None, index
            parts.append(PARAM)
            index = end
        if index < len(source) and source[index] == "+":
            index += 1
            continue
        return ("".join(parts) if literal else None), index


def _request_path(text: str) -> str | None:
    """Return the path of a request target, or ``None`` when it is no path of this project's API."""
    text = text.strip()
    if text.startswith(PARAM + "/"):  # ``${BASE}/kiln/lich``
        text = text[len(PARAM) :]
    elif re.match(r"https?://", text, re.IGNORECASE):
        parts = urlsplit(text)
        if (parts.hostname or "").lower() not in _LOCAL_HOSTS:
            return None
        text = parts.path
    text = re.split(r"[?#]", text, maxsplit=1)[0]
    if not text.startswith("/") or text.startswith("//") or any(char.isspace() for char in text):
        return None
    return text


def _script_text(path: str, content: str) -> str:
    """Return the script parts of a file at their original line numbers."""
    if not path.lower().endswith((".html", ".htm", ".vue", ".svelte")):
        return content
    kept: list[str] = []
    position = 0
    for match in _SCRIPT_RE.finditer(content):
        kept.append("\n" * content.count("\n", position, match.start(1)))
        kept.append(match.group(1) + ";")
        position = match.end(1)
    return "".join(kept)


def api_calls(path: str, content: str) -> list[ApiCall]:
    """Return the calls in a frontend file whose argument is a request path."""
    if not path.lower().endswith(FRONTEND_SUFFIXES) or len(content) > _MAX_SCRIPT_CHARS or _SERVER_SCRIPT_RE.search(content):
        return []
    try:
        return _scan_calls(_script_text(path, content))
    except RecursionError:  # Templates nested beyond what a person writes.
        return []


def _scan_calls(source: str) -> list[ApiCall]:
    calls: list[ApiCall] = []
    index = 0
    line = 1
    counted = 0
    while index < len(source) and len(calls) < _MAX_CALLS:
        if source[index] == "(":
            callee = _CALLEE_RE.search(source, max(0, index - 200), index)
            if callee is not None:
                line += source.count("\n", counted, index)
                counted = index
                call = _read_call(source, index + 1, callee.group(1).replace("?.", "."), line)
                if call is not None:
                    calls.append(call)
        index = _skip_token(source, index)
    return calls


def _read_call(source: str, start: int, caller: str, line: int) -> ApiCall | None:
    receiver, _, name = caller.rpartition(".")
    name = name.lower()
    if name in _NOT_REQUESTS or _KEYED_STORE_RE.search(receiver):
        return None
    first = _skip_space(source, start)
    if first >= len(source) or source[first] == ")":
        return None
    method = _VERBS.get(name)
    if source[first] == "{":  # axios({url: "/x", method: "post"})
        end = _skip_until(source, first + 1, "}")
        options = source[first:end]
        url = _URL_OPTION_RE.search(options)
        if url is None or not _CLIENT_WORD_RE.search(caller):
            return None
        text, _ = _read_text(source, first + url.end())
        method = method or "GET"
    else:
        text, after = _read_text(source, first)
        if text is not None and text.upper() in HTTP_METHODS and after < len(source) and source[after] == ",":
            method = text.upper()  # request("POST", "/x")
            text, after = _read_text(source, after + 1)
        if text is None:
            return None
        options = source[after : _skip_until(source, after, "")]
        positional = re.match(r"\s*,\s*([\"'`])([A-Za-z]+)\1", options)
        if positional and positional.group(2).upper() in HTTP_METHODS:
            method = positional.group(2).upper()  # request("/x", "POST")
        if method is None and name == "fetch" and not re.match(r"\s*,\s*[^\s{)]", options):
            method = "GET"
    option = _METHOD_OPTION_RE.search(options)
    if option is not None and name not in _VERBS:
        verb = (option.group("verb") or "").upper()
        method = verb if verb in HTTP_METHODS else None
    elif option is None and "..." in options and name == "fetch":
        method = None  # Spread options may carry a method.
    path = _request_path(text) if text is not None else None
    if path is None:
        return None
    return ApiCall(method, path, line, caller, known_client=name in _VERBS or bool(_CLIENT_WORD_RE.search(caller)))


# -- comparison ----------------------------------------------------------------


def _call_segments(path: str) -> tuple[tuple[str, ...], str | None]:
    """Split a call's path; the second value is the literal start of a last segment with an unknown end."""
    parts = [part for part in path.split("/") if part]
    while parts and _BASE_SEGMENT_RE.match(parts[0]):
        parts.pop(0)
    opened = None
    if parts and parts[-1] != PARAM and parts[-1].endswith(PARAM) and parts[-1].count(PARAM) == 1:
        opened = parts.pop()[: -len(PARAM)]  # ``/kiln/lich${query}``
    return tuple(PARAM if PARAM in part else part for part in parts), opened


def _matches(call: tuple[str, ...], route: tuple[str, ...]) -> bool:
    if route[:1] == (REST,):
        return True
    if not call:
        return not route
    if not route:
        return False
    if call[0] == PARAM:  # A value may hold more than one segment.
        return any(_matches(call[1:], route[count:]) for count in range(1, len(route) + 1))
    return (route[0] == PARAM or route[0] == call[0]) and _matches(call[1:], route[1:])


def _route_allows(segments: tuple[str, ...], opened: str | None, route: tuple[str, ...]) -> bool:
    if opened is None:
        return _matches(segments, route)
    return any(_matches(segments, route[:count]) and (route[count] in (PARAM, REST) or route[count].startswith(opened)) for count in range(len(route)))


def compare(calls: Iterable[ApiCall], table: RouteTable) -> list[Finding]:
    """Classify every call against the routes; see the module docstring for what stays unresolved."""
    calls = list(calls)
    resources = table.resources
    judged: list[tuple[ApiCall, str]] = []
    proven: set[str] = set()
    for call in calls:
        segments, opened = _call_segments(call.path)
        matching = [route for route in (*table.routes, *table.loose) if _route_allows(segments, opened, route.segments)]
        # ``/{path:path}`` serves a single-page app or a proxy: it answers any path and proves none.
        catch_all = [route for route in matching if route.segments[:1] == (REST,)]
        matching = [route for route in matching if route not in catch_all]
        if not matching and any(call.method in (None, route.method) for route in catch_all):
            judged.append((call, "unresolved"))
        elif matching:
            if len(segments) + (opened is not None) >= 2:
                proven.add(call.caller)
            exact = call.method is None or call.method in ("HEAD", "OPTIONS") or any(route.method == call.method for route in matching)
            judged.append((call, "ok" if exact else "wrong_method"))
        elif segments and segments[0] in resources:
            judged.append((call, "unknown_path"))
        else:
            judged.append((call, "unresolved"))
    findings = []
    for call, result in judged:
        # A function with an unknown name counts as a client once another of its calls hits a real route.
        certain = table.complete and (call.known_client or call.caller in proven)
        findings.append(Finding(call, result if result == "ok" or certain else "unresolved"))
    return findings


def describe_mismatch(finding: Finding, file: str | None = None) -> str:
    """Describe one mismatch, such as ``lo.js:134 PATCH /lo/{}/state: no such path``."""
    call = finding.call
    where = f"{file}:{call.line}" if file else f"line {call.line}"
    problem = "no such path" if finding.result == "unknown_path" else "the path exists, but not with this method"
    return f"{where} {call.method + ' ' if call.method else ''}{call.path}: {problem}"
