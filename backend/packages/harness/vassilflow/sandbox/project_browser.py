"""Open the pages of a project in a browser that has no network.

The program runs in the disposable offline container of the test runner. The
browser is one that is installed on this machine: headless, sandboxed, with an
empty profile. Its only way out is a proxy in this process that knows a single
address, the program's, and refuses every other one. The proxy reaches the
program through the container's own pipes, so no port of it is ever published.
"""

import asyncio
import importlib.util
import json
import re
import struct
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Awaitable, Callable, Iterator, Mapping, Sequence
from concurrent.futures import Future
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

from vassilflow.sandbox.project_runner import _TIMEOUT, _command, _docker_env, _end, _in_slot
from vassilflow.sandbox.project_service import validate_entry

# A page on localhost counts as secure, like it does for the person who opens it.
_HOST = "localhost:8000"
ORIGIN = f"http://{_HOST}"
MAX_STEPS = 20
_MAX_BODY = 8 * 1024 * 1024
_MAX_HEAD = 256 * 1024
_START_WAIT = 25
_LOAD_WAIT = 15_000
_STEP_WAIT = 5_000
# The container ends itself at the runner's limit; the browser gives up before that.
_SESSION_WAIT = _TIMEOUT - 5
_MAX_LINK = 300
_MAX_TEXT = 6000
_NO_FORWARD = {"connection", "proxy-connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade", "content-length", "date", "server"}

# The proxy carries no UDP, and WebRTC goes around it. The switch has another
# name in Chrome than in Chromium, and an unknown one is ignored in silence, so
# pages do not get the interface either. After a change here, or with a new
# browser, run the live leak test of tests/test_sandbox_tools_security.py.
_NO_NETWORK = (
    "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
    "--webrtc-ip-handling-policy=disable_non_proxied_udp",
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    "--disable-quic",
)
_TAKEN = ("RTCPeerConnection", "webkitRTCPeerConnection", "WebTransport")
_NO_PEERS = f"for (const name of {json.dumps(_TAKEN)}) delete window[name]"

_PROGRAM = """
import importlib, inspect, os, sys
if sys.argv[1] == 'static':
    import http.server
    http.server.ThreadingHTTPServer(('127.0.0.1', 8000), http.server.SimpleHTTPRequestHandler).serve_forever()
# A database in memory would be another, empty one in each thread that answers.
os.environ.update(DATABASE_URL='sqlite:////tmp/program.db', APP_ENV='test')
sys.path.insert(0, os.getcwd())
module, name = sys.argv[1].split(':')
app = getattr(importlib.import_module(module), name)
if inspect.isfunction(app) and not any(p.default is p.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY) for p in inspect.signature(app).parameters.values()):
    app = app()
import uvicorn
uvicorn.run(app, host='127.0.0.1', port=8000, proxy_headers=False, access_log=False)
"""
# Runs with isolated Python outside the project's import path. Frames on the
# pipes are two lengths, a JSON head and a body.
_SERVE = f"""
import http.client, io, json, os, socket, struct, subprocess, sys, threading, time, zipfile
source, sink, lock = sys.stdin.buffer, sys.stdout.buffer, threading.Lock()
def send(head, body=b''):
    data = json.dumps(head).encode()
    with lock:
        sink.write(struct.pack('>II', len(data), len(body)) + data + body)
        sink.flush()
def receive():
    sizes = source.read(8)
    if len(sizes) < 8:
        os._exit(0)
    head, body = struct.unpack('>II', sizes)
    return json.loads(source.read(head)), source.read(body)
def log():
    with open('/tmp/program.log', 'rb') as file:
        file.seek(max(0, os.path.getsize('/tmp/program.log') - 6000))
        return file.read().decode('utf-8', 'replace')
start, archive = receive()
with zipfile.ZipFile(io.BytesIO(archive)) as files:
    files.extractall('/tmp/project')
out = open('/tmp/program.log', 'wb')
program = subprocess.Popen([sys.executable, '-B', '-c', {_PROGRAM!r}, start['entry']], cwd='/tmp/project', stdin=subprocess.DEVNULL, stdout=out, stderr=out)
ready, until = False, time.monotonic() + {_START_WAIT}
while not ready and program.poll() is None and time.monotonic() < until:
    try:
        socket.create_connection(('127.0.0.1', 8000), 1).close()
        ready = True
    except OSError:
        time.sleep(.05)
send({{'ready': ready, 'ended': program.poll() is not None, 'log': '' if ready else log()}})
def answer(head, body):
    if head.get('log'):
        return send({{'id': head['id'], 'ended': program.poll() is not None, 'log': log()}})
    try:
        connection = http.client.HTTPConnection('127.0.0.1', 8000, timeout=15)
        connection.putrequest(head['method'], head['target'], skip_host=True, skip_accept_encoding=True)
        for name, value in head['headers']:
            connection.putheader(name, value)
        if body or head['method'] not in ('GET', 'HEAD'):
            connection.putheader('Content-Length', str(len(body)))
        connection.endheaders(body or None)
        response = connection.getresponse()
        data = response.read({_MAX_BODY} + 1)
        if len(data) > {_MAX_BODY}:
            raise ValueError
        send({{'id': head['id'], 'status': response.status, 'headers': response.getheaders()}}, data)
    except Exception as error:
        send({{'id': head['id'], 'error': type(error).__name__}})
while True:
    threading.Thread(target=answer, args=receive(), daemon=True).start()
"""


class ProgramError(Exception):
    """The program did not start; ``log`` is the end of what it printed."""

    def __init__(self, log: str):
        super().__init__("The program did not start")
        self.log = log


class BrowserUnavailableError(Exception):
    """No browser of this machine can be used."""


@dataclass(frozen=True)
class Response:
    status: int
    headers: list[tuple[str, str]]
    body: bytes

    @property
    def is_html(self) -> bool:
        return any(name.lower() == "content-type" and value.lower().startswith("text/html") for name, value in self.headers)


class _Program:
    """The project's program in its container."""

    def __init__(self, process: subprocess.Popen):
        self._process = process
        self._waiting: dict[int, Future] = {}
        self._lock, self._last = threading.Lock(), 0

    def _send(self, head: Mapping[str, Any], body: bytes = b"") -> None:
        data = json.dumps(head).encode()
        assert self._process.stdin is not None
        self._process.stdin.write(struct.pack(">II", len(data), len(body)) + data + body)
        self._process.stdin.flush()

    def _receive(self) -> tuple[dict[str, Any], bytes]:
        def exactly(size: int) -> bytes:
            assert self._process.stdout is not None
            data = self._process.stdout.read(size)
            if len(data) < size:
                raise ConnectionError("The container ended")
            return data

        head, body = struct.unpack(">II", exactly(8))
        # The bytes come from a container that runs an agent's code.
        if head > _MAX_HEAD or body > _MAX_BODY:
            raise ConnectionError("Unexpected data from the container")
        try:
            found = json.loads(exactly(head))
        except (ValueError, RecursionError):
            found = None
        if not isinstance(found, dict):
            raise ConnectionError("Unexpected data from the container")
        return found, exactly(body)

    def start(self, snapshot: bytes, entry: str) -> None:
        self._send({"entry": entry}, snapshot)
        head, _ = self._receive()
        if not head.get("ready"):
            if not head.get("ended"):
                # It still runs, so this is no error of its own that anybody could name.
                raise TimeoutError("The program was not ready in time")
            raise ProgramError(str(head.get("log") or "")[-_MAX_TEXT:])
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        try:
            while True:
                head, body = self._receive()
                with self._lock:
                    waiting = self._waiting.pop(head.get("id", 0), None)
                if waiting is not None:
                    waiting.set_result((head, body))
        except Exception as error:
            # Whatever ends the reading, nobody may go on waiting for an answer.
            with self._lock:
                waiting, self._waiting, self._last = list(self._waiting.values()), {}, -1
            for future in waiting:
                future.set_exception(ConnectionError(str(error)))

    def _ask(self, head: Mapping[str, Any], body: bytes = b"") -> tuple[dict[str, Any], bytes]:
        future: Future = Future()
        with self._lock:
            if self._last < 0:
                raise ConnectionError("The container ended")
            self._last += 1
            self._waiting[self._last] = future
            self._send({**head, "id": self._last}, body)
        return future.result(timeout=20)

    def request(self, method: str, target: str, headers: Sequence[tuple[str, str]] = (), body: bytes = b"") -> Response:
        kept = [("Host", _HOST), *((name, value) for name, value in headers if name.lower() not in {*_NO_FORWARD, "host"})]
        head, data = self._ask({"method": method, "target": target, "headers": kept}, body)
        try:
            return Response(int(head["status"]), [(str(name), str(value)) for name, value in head["headers"]], data)
        except (KeyError, TypeError, ValueError) as error:
            raise ConnectionError(f"The program gave no answer ({head.get('error')})") from error

    @property
    def ended(self) -> bool:
        with self._lock:
            return self._last < 0

    def report(self) -> tuple[bool, str]:
        """Whether the program itself ended, inside a container that may still run, and the end of its output."""
        try:
            head, _ = self._ask({"log": True})
        except (ConnectionError, OSError, TimeoutError):
            return self.ended, ""
        return bool(head.get("ended")), str(head.get("log") or "")

    def log(self) -> str:
        return self.report()[1]


@contextmanager
def _program(image: str, snapshot: bytes, entry: str, cancelled: threading.Event, limit: int = _TIMEOUT) -> Iterator[_Program]:
    """Start a program; its container ends itself after ``limit`` seconds."""
    validate_entry(entry)
    env = _docker_env()
    with tempfile.TemporaryDirectory(prefix="vf-page-") as directory:
        cidfile = Path(directory) / "container.id"
        if cancelled.is_set():
            raise InterruptedError
        process = subprocess.Popen(_command(image, cidfile, script=_SERVE, limit=limit), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        done, deadline = threading.Event(), time.monotonic() + limit + 15

        def end_in_time() -> None:
            # Docker can hang before there is a container that ends itself.
            while not done.wait(0.2):
                if cancelled.is_set() or time.monotonic() > deadline:
                    process.kill()
                    return

        threading.Thread(target=end_in_time, daemon=True).start()
        try:
            program = _Program(process)
            try:
                program.start(snapshot, entry)
            except TimeoutError:
                raise
            except OSError as error:
                if cancelled.is_set():
                    raise InterruptedError from error
                raise RuntimeError("Isolated environment unavailable") from error
            yield program
        finally:
            done.set()
            _end(process, cidfile, env)
            for pipe in (process.stdin, process.stdout):
                try:
                    if pipe is not None:
                        pipe.close()
                except OSError:
                    pass


class _ProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 30

    def log_message(self, *args: Any) -> None:
        pass

    def _answer(self, status: int, headers: Sequence[tuple[str, str]] = (), body: bytes = b"") -> None:
        self.send_response_only(status)
        for name, value in headers:
            if name.lower() not in _NO_FORWARD:
                self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD" and status not in (204, 304):
            self.wfile.write(body)

    def do_CONNECT(self) -> None:
        # No answer at all, as without a network: a page takes any answer, also a refusal, for a reached server.
        self.close_connection = True

    def _relay(self) -> None:
        url = urlsplit(self.path)
        if url.scheme != "http" or url.netloc != _HOST:
            return self.do_CONNECT()
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            size = -1
        if not 0 <= size <= _MAX_BODY or self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            return self._answer(413)
        body = self.rfile.read(size)
        target = (url.path or "/") + (f"?{url.query}" if url.query else "")
        try:
            found = self.server.program.request(self.command, target, self.headers.items(), body)  # type: ignore[attr-defined]
        except OSError:
            # An answer of the proxy would look like one of the program.
            return self.do_CONNECT()
        self._answer(found.status, found.headers, found.body)

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _relay


class _Proxy(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, program: _Program | None):
        self.program = program
        super().__init__(("127.0.0.1", 0), _ProxyHandler)

    def handle_error(self, request: Any, client_address: Any) -> None:
        # The browser drops connections when it closes.
        pass


@contextmanager
def _proxy(program: _Program | None) -> Iterator[int]:
    server = _Proxy(program)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()


def browser_installed() -> bool:
    """Whether the package that drives a browser is there; the browser itself is only known once it starts."""
    return importlib.util.find_spec("playwright") is not None


@dataclass
class Visit:
    """What happened on a page since it was opened."""

    # Uncaught errors of its scripts, or a page that stays empty. A file that the network has can be the reason.
    errors: list[str] = field(default_factory=list)
    # What the program itself answered wrongly.
    problems: list[str] = field(default_factory=list)
    # Not wrong for sure: messages, and answers that a page may expect.
    notes: list[str] = field(default_factory=list)
    # Requests that the program did not answer in time: too slow, too large or ended.
    lost: list[str] = field(default_factory=list)
    outside: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)

    def add(self, kind: list[str], text: str) -> None:
        text = text.strip()[:400]
        if text and text not in kind and len(kind) < 20:
            kind.append(text)


def _watch(page: Any, visit: Visit) -> None:
    from playwright.async_api import Error

    def failed(error: Error) -> None:
        # A page that misses what this browser took away is not broken.
        ours = any(name in error.message for name in _TAKEN)
        visit.add(visit.notes if ours else visit.errors, f"{error.name or 'Error'}: {error.message}".splitlines()[0])

    def answered(response: Any) -> None:
        url, kind = response.url, response.request.resource_type
        if not url.startswith(f"{ORIGIN}/") or urlsplit(url).path == "/favicon.ico" or response.status < 400:
            return
        text = f"{response.request.method} {url.removeprefix(ORIGIN)} returned {response.status}"
        # A page may well expect a 401 or 404 from its API, but not from its own files.
        broken = response.status >= 500 or kind in ("script", "stylesheet", "image", "font", "media")
        visit.add(visit.problems if broken else visit.notes, text)

    def asked(request: Any) -> None:
        if urlsplit(request.url).scheme in ("http", "https", "ws", "wss") and not request.url.startswith(f"{ORIGIN}/"):
            visit.add(visit.outside, request.url)

    def unanswered(request: Any) -> None:
        if request.url.startswith(f"{ORIGIN}/") and request.failure != "net::ERR_ABORTED":
            text = f"{request.method} {request.url.removeprefix(ORIGIN)} got no answer"
            visit.add(visit.lost, text)
            visit.add(visit.notes, text)

    async def answer_dialog(dialog: Any) -> None:
        visit.add(visit.notes, f"{dialog.type} dialog, accepted: {dialog.message}")
        await dialog.accept()

    page.on("pageerror", failed)
    page.on("response", answered)
    page.on("request", asked)
    page.on("requestfailed", unanswered)
    page.on("dialog", answer_dialog)
    # Chrome also logs each failed request, which the answers above already tell.
    page.on("console", lambda message: visit.add(visit.notes, f"console error: {message.text}") if message.type == "error" and not message.text.startswith("Failed to load resource") else None)


async def _settle(page: Any) -> None:
    from playwright.async_api import TimeoutError as BrowserTimeout

    try:
        await page.wait_for_load_state("networkidle", timeout=3000)
    except BrowserTimeout:
        pass
    await page.wait_for_timeout(150)


_IS_EMPTY = """() => {
  const body = document.body;
  if (!body) return true;
  if (body.innerText.trim()) return false;
  return ![...body.querySelectorAll('img,svg,canvas,video,iframe,input,button,select,textarea')].some((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; });
}"""


def _address(path: str) -> str:
    """The program's address for a path. Whatever a page or an agent writes there, such as ``file://``, stays below the program's own."""
    return f"{ORIGIN}/{quote(path.removeprefix(ORIGIN).lstrip('/'), safe="/%?#&=+:;,@!$'()*~[]")}"


def _inside(url: str) -> bool:
    return url.startswith((f"{ORIGIN}/", f"blob:{ORIGIN}/", "about:blank", "chrome-error://"))


async def _open(page: Any, visit: Visit, path: str) -> bool:
    """Go to a path. False when a plain answer was there and no page, such as JSON or a 404."""
    from playwright.async_api import Error
    from playwright.async_api import TimeoutError as BrowserTimeout

    try:
        response = await page.goto(_address(path), wait_until="load", timeout=_LOAD_WAIT)
        await _settle(page)
        if not _inside(page.url):
            return False
        if response is not None and response.status < 400 and await page.evaluate(_IS_EMPTY):
            visit.add(visit.errors, "The page shows nothing")
        visit.links = [link for link in await page.evaluate("() => [...document.querySelectorAll('a[href]')].map((a) => a.href)") if link.startswith(f"{ORIGIN}/") and len(link) <= _MAX_LINK][:50]
    except BrowserTimeout:
        visit.add(visit.lost, "The page was not there in time")
        return True
    except Error as error:
        visit.add(visit.errors, f"The page did not load: {error.message}".splitlines()[0])
        return True
    return response is None or response.status >= 500 or response.status < 400 and "html" in response.headers.get("content-type", "")


async def _browse[T](channel: str, port: int, cancelled: threading.Event, use: Callable[[Any], Awaitable[T]], wait: float) -> T:
    from playwright.async_api import Error, async_playwright

    async def session() -> T:
        async with async_playwright() as driver:
            try:
                browser = await driver.chromium.launch(
                    channel=None if channel == "chromium" else channel,
                    headless=True,
                    # Off by default there. The page holds an agent's code.
                    chromium_sandbox=True,
                    proxy={"server": f"http://127.0.0.1:{port}", "bypass": "<-loopback>"},
                    args=list(_NO_NETWORK),
                    timeout=20_000,
                )
            except Error as error:
                raise BrowserUnavailableError(error.message.splitlines()[0]) from error
            try:
                context = await browser.new_context(viewport={"width": 1280, "height": 800}, service_workers="block", accept_downloads=False)
                context.set_default_timeout(_STEP_WAIT)
                await context.add_init_script(_NO_PEERS)
                return await use(context)
            except Error as error:
                raise BrowserUnavailableError(error.message.splitlines()[0]) from error
            finally:
                await browser.close()

    task = asyncio.ensure_future(session())
    deadline = asyncio.get_running_loop().time() + wait
    while not task.done():
        await asyncio.wait({task}, timeout=0.2)
        stopped, late = cancelled.is_set(), asyncio.get_running_loop().time() > deadline
        if not task.done() and (stopped or late):
            task.cancel()
            await asyncio.wait({task}, timeout=10)
            raise InterruptedError if stopped else TimeoutError
    return await task


def _run_browser[T](channel: str, port: int, cancelled: threading.Event, use: Callable[[Any], Awaitable[T]], started: float | None = None, limit: int = _TIMEOUT) -> T:
    """Run ``use`` with a browser; ``started`` is when the container began, whose ``limit`` the browser shares."""
    # The container ends itself at its limit; the browser gives up before that.
    wait = limit - 5 - (time.monotonic() - started if started is not None else 0)
    # Playwright starts a process, which only this loop can do on Windows. The host may run on another one.
    with asyncio.Runner(loop_factory=asyncio.ProactorEventLoop if sys.platform == "win32" else None) as runner:
        return runner.run(_browse(channel, port, cancelled, use, wait))


def _page_of(url: str) -> str:
    return url.removeprefix(ORIGIN).split("#")[0] or "/"


def open_pages(image: str, snapshot: bytes, entry: str, pages: Sequence[str], *, limit: int, channel: str, cancelled: threading.Event, follow: bool = True) -> tuple[dict[str, Visit], str]:
    """Open the pages of a program that answer with HTML or crash; with ``follow`` also the ones that they link to; at most ``limit``.

    Returns what happened on each and the end of the program's own output.
    Raises ``ProgramError`` when the program does not start, and TimeoutError
    when it starts and then answers nothing.
    """

    def run() -> tuple[dict[str, Visit], str]:
        started = time.monotonic()
        with _program(image, snapshot, entry, cancelled) as program, _proxy(program) as port:
            visits: dict[str, Visit] = {}
            queue, crashed, silent = [], [], False
            for page in (_page_of(_address(page)) for page in pages):
                if time.monotonic() - started > _SESSION_WAIT / 2:
                    break
                try:
                    found = program.request("GET", page, [("Accept", "text/html")])
                except OSError:
                    silent = True
                    continue
                if found.status >= 500:
                    crashed.append(page)
                elif found.status in (301, 302, 303, 307, 308) or found.is_html and found.status < 400:
                    queue.append(page)
            queue = [*queue[:1], *crashed, *queue[1:]]
            if not queue:
                if silent:
                    raise TimeoutError("The program answers nothing")
                return {}, ""

            async def use(context: Any) -> None:
                seen: set[str] = set()
                while queue and len(visits) < limit and len(seen) < 3 * limit:
                    path = queue.pop(0)
                    if path in seen:
                        continue
                    seen.add(path)
                    visit = Visit()
                    page = await context.new_page()
                    _watch(page, visit)
                    if await _open(page, visit, path):
                        visits[path] = visit
                    await page.close()
                    if follow:
                        queue.extend(target for link in visit.links if (target := _page_of(link)) not in seen and target not in queue)

            _run_browser(channel, port, cancelled, use, started)
            if program.ended:
                raise TimeoutError("The program ended while its pages were open")
            return visits, program.log()

    return _in_slot(cancelled, run)


@dataclass(frozen=True)
class Step:
    """One thing that a person does on a page. ``target`` is what they read there: a label, a button's text."""

    action: str
    target: str = ""
    value: str = ""

    def __str__(self) -> str:
        return " ".join([self.action, *(json.dumps(text, ensure_ascii=False) for text in (self.target, self.value) if text)])


@dataclass
class Trial:
    """Where a series of steps on the pages ended."""

    visit: Visit
    done: list[str] = field(default_factory=list)
    # Why the last step could not be done; the ones after it were not tried.
    failed: str | None = None
    page: str = ""
    title: str = ""
    text: str = ""
    controls: list[str] = field(default_factory=list)
    screenshot: bytes = b""
    log: str = ""


_CONTROLS = """() => [...document.querySelectorAll('input,select,textarea,button,[role=button]')].filter((e) => e.type !== 'hidden' && e.getClientRects().length).slice(0, 60).map((e) => {
  const label = e.labels && e.labels[0] ? e.labels[0].innerText : e.getAttribute('aria-label') || e.innerText || e.placeholder || e.name || e.id || '';
  const kind = e.tagName === 'INPUT' ? e.type : e.getAttribute('role') || e.tagName.toLowerCase();
  const isSwitch = e.type === 'checkbox' || e.type === 'radio';
  const value = e.type === 'password' ? '' : isSwitch ? (e.checked ? 'on' : 'off') : e.tagName === 'SELECT' ? [...e.selectedOptions].map((o) => o.text).join(', ') : e.tagName === 'BUTTON' ? '' : e.value || '';
  return `${kind} "${label.trim().slice(0, 80)}"` + (value ? ` = "${value.slice(0, 80)}"` : '') + (e.disabled ? ' (disabled)' : '');
})"""


async def _locate(page: Any, step: Step) -> tuple[Any, int]:
    """The first visible element that a step means, and how many there are."""
    target = step.target
    if re.match(r"(?:css=|[#.\[])", target):
        choices = [page.locator(target.removeprefix("css="))]
    else:
        fields = [page.get_by_label(target, exact=True), page.get_by_label(target), page.get_by_placeholder(target), page.locator(f"[name={json.dumps(target)}]")]
        named = [page.get_by_role(role, name=target, exact=exact) for exact in (True, False) for role in ("button", "link", "tab", "menuitem", "option", "checkbox", "radio")]
        texts = [page.get_by_text(target, exact=True), page.get_by_text(target)]
        choices = [*named, *fields, *texts] if step.action == "click" else fields
    until = asyncio.get_running_loop().time() + _STEP_WAIT / 1000
    while True:
        for choice in choices:
            seen = choice.filter(visible=True)
            if count := await seen.count():
                return seen.first, count
        if asyncio.get_running_loop().time() > until:
            raise LookupError(f"nothing visible on the page fits {json.dumps(target, ensure_ascii=False)}")
        await page.wait_for_timeout(100)


async def _do(page: Any, step: Step) -> str:
    """Do one step; returns a remark on it, or nothing."""
    if step.action == "open":
        response = await page.goto(_address(step.target or step.value), wait_until="load", timeout=_LOAD_WAIT)
        await _settle(page)
        return f"answered {response.status}" if response is not None else ""
    if step.action == "wait":
        text = step.value or step.target
        await page.get_by_text(text).filter(visible=True).first.wait_for(state="visible", timeout=2 * _STEP_WAIT)
        return ""
    if step.action == "press" and not step.target:
        await page.keyboard.press(step.value)
        await _settle(page)
        return ""
    element, count = await _locate(page, step)
    match step.action:
        case "fill":
            await element.fill(step.value)
        case "select":
            await element.select_option(step.value)
        case "press":
            await element.press(step.value)
        case _:
            await element.click()
    await _settle(page)
    return f"{count} elements fit, used the first" if count > 1 else ""


async def _try_steps(context: Any, steps: Sequence[Step], trial: Trial) -> None:
    from playwright.async_api import Error

    context.on("page", lambda page: _watch(page, trial.visit))
    page = await context.new_page()
    for step in steps:
        try:
            remark = await _do(page, step)
        except (Error, LookupError) as error:
            trial.failed = f"{step}: {str(error).splitlines()[0]}"[:400]
            break
        trial.done.append(f"{step}{f': {remark}' if remark else ''}")
        if context.pages and context.pages[-1] is not page:
            page = context.pages[-1]
            await _settle(page)
            trial.done.append("(the page opened a new tab; the next steps are in it)")
        if not _inside(page.url):
            trial.failed = f"{step}: the page left the program"
            return
    trial.page, trial.title = _page_of(page.url), await page.title()
    trial.text = (await page.inner_text("body"))[:_MAX_TEXT]
    trial.controls = await page.evaluate(_CONTROLS)
    trial.screenshot = await page.screenshot(type="png")


def try_steps(image: str, snapshot: bytes, entry: str, steps: Sequence[Step], *, channel: str, cancelled: threading.Event) -> Trial:
    """Use the pages of a program like a person does; stops at the first step that cannot be done."""

    def run() -> Trial:
        started = time.monotonic()
        with _program(image, snapshot, entry, cancelled) as program, _proxy(program) as port:
            trial = Trial(Visit())
            _run_browser(channel, port, cancelled, lambda context: _try_steps(context, steps, trial), started)
            trial.log = program.log()
            return trial

    return _in_slot(cancelled, run)


_SCRIPT = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.IGNORECASE | re.DOTALL)


def inline_scripts(html: str) -> list[str]:
    """The classic scripts inside a page, as far as they are whole: a template's own marks are no JavaScript."""
    found = []
    for attributes, code in _SCRIPT.findall(html):
        kind = re.search(r"\btype\s*=\s*[\"']?([\w/+-]+)", attributes, re.IGNORECASE)
        if re.search(r"\bsrc\s*=", attributes, re.IGNORECASE) or kind and kind[1].lower() not in ("text/javascript", "application/javascript"):
            continue
        if code.strip() and not re.search(r"\{\{|\{%|<%|<\?", code):
            found.append(code)
    return found


def script_errors(scripts: Sequence[str], *, channel: str, cancelled: threading.Event) -> list[str | None]:
    """Why each script cannot be read, or None. Nothing of them runs."""

    async def use(context: Any) -> list[str | None]:
        page = await context.new_page()
        session = await context.new_cdp_session(page)
        await session.send("Runtime.enable")
        found: list[str | None] = []
        for code in scripts:
            result = await session.send("Runtime.compileScript", {"expression": code, "sourceURL": "", "persistScript": False})
            details = result.get("exceptionDetails")
            error = ((details or {}).get("exception") or {}).get("description") or (details or {}).get("text")
            found.append(f"{error.splitlines()[0]} (line {details['lineNumber'] + 1} of the script)" if details else None)
        return found

    with _proxy(None) as port:
        return _in_slot(cancelled, lambda: _run_browser(channel, port, cancelled, use))
