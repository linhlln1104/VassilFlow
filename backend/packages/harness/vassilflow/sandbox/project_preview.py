"""Keep a program of a thread running for its owner, who looks at it and uses it.

The same offline container and the same browser without a network as in
``project_browser``. Only pictures of the page leave here, and only mouse and
keyboard events come in: no code of the program reaches the owner's browser.
A run works on a copy of the files, so nothing that happens in it is kept.
"""

import asyncio
import base64
import logging
import math
import re
import threading
import time
import uuid
from collections import deque
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import urlsplit

from vassilflow.sandbox.project_browser import ORIGIN, BrowserUnavailableError, ProgramError, _address, _inside, _Program, _program, _proxy, _run_browser
from vassilflow.sandbox.project_checks import Site
from vassilflow.sandbox.project_runner import CapacityError

logger = logging.getLogger(__name__)

IDLE = 15 * 60
# The container cannot be told later to live longer.
_LONGEST = 3 * 60 * 60
_MAX_RUNNING = 3
_FRAME_GAP = 1 / 15
_QUALITY = 75
_MAX_EVENTS = 200
_MAX_TYPED = 20_000
_EVENT_WAIT = 10
_LOAD_WAIT = 15_000
_SIZE = (1280, 800)
_KEY = re.compile(r"(?:(?:Control|Meta|Alt|Shift)\+){0,3}(?:[A-Za-z0-9]{1,20}|[!-~])")

# The list of a <select> is a window of its own that no picture of the page
# shows, so the owner gets it as a list to choose from.
_FIND_SELECT = """([x, y]) => {
  const e = document.elementFromPoint(x, y)?.closest('select');
  return e && !e.disabled && !e.multiple && e.size < 2 ? e : null;
}"""
_READ_SELECT = """(e) => {
  const r = e.getBoundingClientRect();
  return { options: [...e.options].slice(0, 500).map((o) => ({ label: o.label.slice(0, 200), disabled: o.disabled })), selected: e.selectedIndex, rect: [r.x, r.y, r.width, r.height] };
}"""
_POINT = """([x, y]) => {
  let e = document.elementFromPoint(x, y);
  if (!e) return null;
  // The drawing inside an icon means the icon.
  const icon = e.closest('svg');
  if (icon) e = icon;
  const r = e.getBoundingClientRect(), steps = [];
  for (let n = e; n && n.nodeType === 1 && steps.length < 5; n = n.parentElement) {
    const tag = n.tagName.toLowerCase();
    if (n.id) { steps.unshift(`${tag}#${n.id}`); break; }
    const name = typeof n.className === 'string' ? n.className.trim().split(/\\s+/).filter(Boolean).slice(0, 2).map((c) => `.${c}`).join('') : '';
    const same = n.parentElement ? [...n.parentElement.children].filter((c) => c.tagName === n.tagName) : [];
    steps.unshift(tag + name + (same.length > 1 ? `:nth-of-type(${same.indexOf(n) + 1})` : ''));
    if (tag === 'body') break;
  }
  const label = e.labels && e.labels[0] ? e.labels[0].innerText : '';
  const text = label || e.getAttribute('aria-label') || e.innerText || e.getAttribute('placeholder') || e.getAttribute('alt') || e.getAttribute('title') || '';
  return { tag: e.tagName.toLowerCase(), selector: steps.join(' > '), text: text.trim(), rect: [r.x, r.y, r.width, r.height] };
}"""
_SELECTED = """() => {
  const e = document.activeElement;
  // A password stays where it is, as in any browser.
  if (e && 'selectionStart' in e && e.type !== 'password' && e.selectionStart !== null) return e.value.slice(e.selectionStart, e.selectionEnd);
  return String(getSelection());
}"""

Viewer = Callable[[bytes | dict[str, Any]], None]


def _number(value: Any, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return low
    return min(high, max(low, number)) if math.isfinite(number) else low


class Preview:
    """One run of one program. Everything public may be called from any thread."""

    def __init__(self, user_id: str, thread_id: str, site: Site):
        self.id, self.user_id, self.thread_id, self.site = uuid.uuid4().hex, user_id, thread_id, site
        self.state, self.reason = "starting", None
        # What the host knew about the program's files when it asked for this run.
        self.files: Any = None
        self._log, self._url, self._title = "", site.pages[0] if site.pages else "/", ""
        self._errors: deque[str] = deque(maxlen=30)
        self._viewers: set[Viewer] = set()
        self._lock, self._cancelled, self.ended = threading.Lock(), threading.Event(), threading.Event()
        self._why: str | None = None
        self._used = time.monotonic()
        self._program: _Program | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._events: deque[dict[str, Any]] = deque()
        # Belong to the browser's loop.
        self._wake: asyncio.Event | None = None
        self._size = _SIZE
        self._dialog: Any = None
        self._select: Any = None
        self._cast: Any = None
        self._casting = False

    # -- for the host --------------------------------------------------------

    def status(self) -> dict[str, Any]:
        return {"id": self.id, "thread_id": self.thread_id, "folder": self.site.folder, "entry": self.site.entry, "state": self.state, "reason": self.reason, "path": self._url, "title": self._title}

    def output(self) -> tuple[str, list[str]]:
        """The end of what the program printed, and the errors of its pages. Waits for the container."""
        program = self._program
        if self.state == "running" and program is not None:
            self._log = program.log() or self._log
        return self._log, list(self._errors)

    def stop(self, why: str = "stopped") -> None:
        with self._lock:
            self._why = self._why or why
        self._cancelled.set()

    def watch(self, viewer: Viewer) -> Callable[[], None]:
        """Send pictures and news to ``viewer`` until the returned function is called. It must not block."""
        with self._lock:
            self._viewers.add(viewer)
        viewer({"type": "state", **self.status()})
        self.send({"type": "look"})

        def leave() -> None:
            with self._lock:
                self._viewers.discard(viewer)
            self.send({"type": "left"})

        return leave

    def send(self, event: Mapping[str, Any]) -> None:
        """Hand on something that the owner did on the page."""
        if event.get("type") != "left":
            self._used = time.monotonic()
        with self._lock:
            loop = self._loop
        if loop is not None:
            try:
                loop.call_soon_threadsafe(self._put, dict(event))
            except RuntimeError:
                # The browser just closed.
                pass

    # -- the run, in a thread of its own ---------------------------------------

    def run(self, image: str, channel: str, capture: Callable[[], bytes], after: "Preview | None") -> None:
        reason = "failed"
        try:
            if after is not None:
                # Two containers and two browsers at once are too much for a small machine.
                after.ended.wait(30)
            started = time.monotonic()
            with _program(image, capture(), self.site.entry, self._cancelled, _LONGEST) as program, _proxy(program) as port:
                self._program = program
                reason = _run_browser(channel, port, self._cancelled, self._serve, started, _LONGEST)
                self._log = program.log() or self._log
        except InterruptedError:
            reason = self._why or "stopped"
        except ProgramError as error:
            reason, self._log = "start", error.log
        except TimeoutError:
            reason = "slow" if self.state == "starting" else "idle"
        except OverflowError:
            reason = "too_large"
        except (FileNotFoundError, NotADirectoryError, PermissionError):
            reason = "files"
        except BrowserUnavailableError as error:
            logger.warning("The browser for a program's pages failed: %s", error)
            reason = "browser"
        except Exception:
            logger.exception("A program's preview broke off")
        finally:
            with self._lock:
                self._loop, self._program = None, None
                self.state, self.reason = "ended", self._why if self._cancelled.is_set() and self._why else reason
            self.ended.set()
            self._tell({"type": "state", **self.status()})

    def _tell(self, message: bytes | dict[str, Any]) -> None:
        with self._lock:
            viewers = list(self._viewers)
        for viewer in viewers:
            viewer(message)

    # -- on the browser's loop --------------------------------------------------

    def _put(self, event: dict[str, Any]) -> None:
        kind, last = event.get("type"), self._events[-1] if self._events else None
        if kind == "dialog":
            # The event that opened it still waits for this answer.
            asyncio.ensure_future(self._answer_dialog(event))
            return
        if last is not None and last.get("type") == kind and (kind in ("move", "size") or kind == "point" and not last.get("pick")):
            self._events[-1] = event
        elif last is not None and kind == last.get("type") == "wheel":
            self._events[-1] = {**event, "dx": _number(last.get("dx"), -1e5, 1e5) + _number(event.get("dx"), -1e5, 1e5), "dy": _number(last.get("dy"), -1e5, 1e5) + _number(event.get("dy"), -1e5, 1e5)}
        elif len(self._events) < _MAX_EVENTS:
            self._events.append(event)
        if self._wake is not None:
            self._wake.set()

    async def _serve(self, context: Any) -> str:
        self._wake = asyncio.Event()
        page = await context.new_page()
        self._cast = await context.new_cdp_session(page)
        crashed = asyncio.Event()
        self._cast.on("Page.screencastFrame", self._frame)
        page.on("framenavigated", lambda frame: asyncio.ensure_future(self._moved(page)) if frame == page.main_frame else None)
        page.on("load", lambda _: asyncio.ensure_future(self._moved(page)))
        page.on("pageerror", lambda error: self._errors.append(f"{error.name or 'Error'}: {error.message}".splitlines()[0][:400]))
        page.on("console", self._said)
        page.on("crash", lambda _: crashed.set())
        page.on("dialog", self._asked)
        page.on("popup", lambda popup: asyncio.ensure_future(self._popup(page, popup)))
        with self._lock:
            self._loop = asyncio.get_running_loop()
        await self._go(page, self._url)
        # The empty page before the first one is no place to go back to.
        await self._cast.send("Page.resetNavigationHistory")
        self.state = "running"
        self._tell({"type": "state", **self.status()})
        await self._look(page)
        work = asyncio.ensure_future(self._work(page))
        looked = time.monotonic()
        try:
            while True:
                await asyncio.wait({work}, timeout=1)
                if work.done():
                    await work
                    return "failed"
                if crashed.is_set():
                    return "failed"
                if time.monotonic() - self._used > IDLE:
                    return "idle"
                if self._viewers and self._dialog is None:
                    await self._name(page)
                if self._program is not None and (self._program.ended or time.monotonic() - looked > 5):
                    ended, self._log = await asyncio.to_thread(self._reported)
                    looked = time.monotonic()
                    if ended:
                        return "exited"
        finally:
            work.cancel()

    def _reported(self) -> tuple[bool, str]:
        program = self._program
        ended, log = program.report() if program is not None else (True, "")
        return ended, log or self._log

    async def _work(self, page: Any) -> None:
        from playwright.async_api import Error

        assert self._wake is not None
        while True:
            await self._wake.wait()
            while self._events:
                event = self._events.popleft()
                if self._dialog is not None and event.get("type") not in ("look", "left"):
                    # The page does nothing until its question has an answer.
                    continue
                try:
                    await asyncio.wait_for(self._do(page, event), _EVENT_WAIT)
                except (Error, TimeoutError) as error:
                    logger.debug("An input of a preview was not taken: %s", type(error).__name__)
            self._wake.clear()

    async def _do(self, page: Any, event: dict[str, Any]) -> None:
        kind = event.get("type")
        x, y = _number(event.get("nx"), 0, 1) * self._size[0], _number(event.get("ny"), 0, 1) * self._size[1]
        button = "right" if event.get("button") == 2 else "left"
        if kind == "move":
            await page.mouse.move(x, y)
        elif kind == "down":
            if button == "left" and await self._offer(page, x, y):
                return
            await page.mouse.move(x, y)
            await page.mouse.down(button=button, click_count=int(_number(event.get("clicks"), 1, 3)))
        elif kind == "up":
            await page.mouse.move(x, y)
            await page.mouse.up(button=button, click_count=int(_number(event.get("clicks"), 1, 3)))
        elif kind == "wheel":
            await page.mouse.move(x, y)
            await page.mouse.wheel(_number(event.get("dx"), -1e5, 1e5), _number(event.get("dy"), -1e5, 1e5))
        elif kind == "text" and isinstance(event.get("text"), str):
            text = event["text"][:_MAX_TYPED]
            # One key at a time for what a page may listen to; at once for what somebody pasted.
            await (page.keyboard.type(text) if len(text) <= 20 else page.keyboard.insert_text(text))
        elif kind == "key" and isinstance(event.get("key"), str) and _KEY.fullmatch(event["key"]):
            await page.keyboard.press(event["key"])
        elif kind == "copy":
            text = str(await page.evaluate(_SELECTED))[:_MAX_TYPED]
            if text:
                self._tell({"type": "copied", "text": text})
                if event.get("cut") is True:
                    await page.keyboard.press("Delete")
        elif kind == "choose" and self._select is not None:
            chosen, self._select = self._select, None
            index = event.get("index")
            if isinstance(index, int) and not isinstance(index, bool) and index >= 0:
                await chosen.select_option(index=index)
        elif kind == "point":
            await self._point(page, x, y, event.get("pick") is True)
        elif kind == "size":
            size = int(_number(event.get("width"), 320, 1920)), int(_number(event.get("height"), 320, 1600))
            if size != self._size:
                self._size = size
                await page.set_viewport_size({"width": size[0], "height": size[1]})
                await self._look(page)
        elif kind == "look":
            await self._look(page)
            if self._dialog is not None:
                self._tell(self._question())
        elif kind == "left":
            if not self._viewers and self._casting:
                self._casting = False
                await self._cast.send("Page.stopScreencast")
        elif kind == "navigate" and isinstance(event.get("path"), str):
            await self._go(page, event["path"][:2000])
        elif kind == "reload":
            await page.reload(wait_until="commit", timeout=_LOAD_WAIT)
        elif kind == "back":
            await page.go_back(wait_until="commit", timeout=_LOAD_WAIT)
        elif kind == "forward":
            await page.go_forward(wait_until="commit", timeout=_LOAD_WAIT)

    async def _go(self, page: Any, path: str) -> None:
        from playwright.async_api import Error

        try:
            await page.goto(_address(path), wait_until="commit", timeout=_LOAD_WAIT)
        except Error as error:
            self._errors.append(error.message.splitlines()[0][:400])

    async def _look(self, page: Any) -> None:
        """Start the stream of pictures again, which sends one of a page that does not change too."""
        if not self._viewers:
            return
        if self._casting:
            await self._cast.send("Page.stopScreencast")
        self._casting = True
        await self._cast.send("Page.startScreencast", {"format": "jpeg", "quality": _QUALITY, "maxWidth": self._size[0], "maxHeight": self._size[1]})
        self._tell(await page.screenshot(type="jpeg", quality=_QUALITY, animations="allow", caret="initial"))

    def _frame(self, frame: Mapping[str, Any]) -> None:
        self._tell(base64.b64decode(frame["data"]))
        # Chrome sends no further picture before this answer. That is the brake.
        asyncio.ensure_future(self._next_frame(frame["sessionId"]))

    async def _next_frame(self, session: int) -> None:
        from playwright.async_api import Error

        await asyncio.sleep(_FRAME_GAP)
        try:
            await self._cast.send("Page.screencastFrameAck", {"sessionId": session})
        except Error:
            pass

    async def _moved(self, page: Any) -> None:
        from playwright.async_api import Error

        if not _inside(page.url) or not page.url.startswith(ORIGIN):
            return
        parts = urlsplit(page.url)
        self._url = (parts.path or "/") + (f"?{parts.query}" if parts.query else "") + (f"#{parts.fragment}" if parts.fragment else "")
        try:
            self._title = (await page.title())[:200]
        except Error:
            self._title = ""
        self._tell({"type": "url", "path": self._url, "title": self._title})

    async def _name(self, page: Any) -> None:
        """A page can change its title and stay where it is."""
        from playwright.async_api import Error

        try:
            title = (await asyncio.wait_for(page.title(), 2))[:200]
        except (Error, TimeoutError):
            return
        if title != self._title:
            self._title = title
            self._tell({"type": "url", "path": self._url, "title": title})

    def _said(self, message: Any) -> None:
        # A browser asks for the icon on its own, and few programs have one.
        where = str(message.location.get("url") or "")
        if message.type != "error" or where.endswith("/favicon.ico"):
            return
        # Chrome leaves the address out of this one, and without it nobody can tell what is missing.
        named = message.text.startswith("Failed to load resource") and where
        self._errors.append(f"{message.text} ({where})"[:400] if named else message.text[:400])

    async def _popup(self, page: Any, popup: Any) -> None:
        """There is one page on the screen, so a new window opens there."""
        from playwright.async_api import Error

        url = None
        try:
            # It exists before it knows its address.
            await popup.wait_for_url(lambda address: address.startswith(f"{ORIGIN}/"), wait_until="commit", timeout=5000)
            url = popup.url
        except Error:
            pass
        try:
            await popup.close()
        except Error:
            pass
        if url:
            await self._go(page, url)

    def _question(self) -> dict[str, Any]:
        dialog = self._dialog
        return {"type": "dialog", "kind": dialog.type, "message": dialog.message[:2000], "value": dialog.default_value[:2000]}

    def _asked(self, dialog: Any) -> None:
        if dialog.type == "beforeunload":
            asyncio.ensure_future(dialog.accept())
            return
        self._dialog = dialog
        self._tell(self._question())

    async def _answer_dialog(self, event: Mapping[str, Any]) -> None:
        from playwright.async_api import Error

        dialog, self._dialog = self._dialog, None
        if dialog is None:
            return
        self._tell({"type": "dialog", "kind": None})
        text = event.get("text")
        try:
            if event.get("accept") is not True:
                await dialog.dismiss()
            elif dialog.type == "prompt":
                await dialog.accept(text[:_MAX_TYPED] if isinstance(text, str) else "")
            else:
                await dialog.accept()
        except Error:
            pass

    def _share(self, rect: Any) -> list[float]:
        """Where something is, as parts of the picture's width and height."""
        values = rect if isinstance(rect, list) and len(rect) == 4 else [0, 0, 0, 0]
        return [_number(value, -1e5, 1e5) / self._size[at % 2] for at, value in enumerate(values)]

    async def _offer(self, page: Any, x: float, y: float) -> bool:
        """Send the options of the list below the pointer. False when there is none."""
        found = (await page.evaluate_handle(_FIND_SELECT, [x, y])).as_element()
        if found is None:
            return False
        shown = await found.evaluate(_READ_SELECT)
        await found.focus()
        self._select = found
        options = [{"label": str(option.get("label")), "disabled": bool(option.get("disabled"))} for option in shown["options"]]
        self._tell({"type": "choices", "options": options, "selected": int(shown["selected"]), "rect": self._share(shown["rect"])})
        return True

    async def _point(self, page: Any, x: float, y: float, pick: bool) -> None:
        found = await page.evaluate(_POINT, [x, y])
        element = {"tag": str(found["tag"])[:40], "selector": str(found["selector"])[:300], "text": " ".join(str(found["text"]).split())[:200], "rect": self._share(found["rect"]), "path": self._url} if isinstance(found, dict) else None
        self._tell({"type": "element", "pick": pick, "element": element})


class Previews:
    """The runs of this process: one per user, and a few in all."""

    def __init__(self) -> None:
        self._runs: dict[str, Preview] = {}
        self._lock = threading.Lock()

    def of(self, user_id: str) -> Preview | None:
        """The user's current run, or the last one that ended."""
        with self._lock:
            return self._runs.get(user_id)

    def start(self, user_id: str, thread_id: str, site: Site, *, image: str, channel: str, capture: Callable[[], bytes]) -> Preview:
        """Start a program. The user's run before it ends."""
        with self._lock:
            before = self._runs.get(user_id)
            if sum(run.state != "ended" for user, run in self._runs.items() if user != user_id) >= _MAX_RUNNING:
                raise CapacityError("Too many programs run at the same time")
            if before is not None:
                before.stop("replaced")
            preview = self._runs[user_id] = Preview(user_id, thread_id, site)
        threading.Thread(target=preview.run, args=(image, channel, capture, before), name="project-preview", daemon=True).start()
        return preview

    def close(self, wait: float = 10) -> int:
        """End all runs, and wait until their containers are gone."""
        with self._lock:
            runs = [run for run in self._runs.values() if run.state != "ended"]
        for run in runs:
            run.stop()
        until = time.monotonic() + wait
        for run in runs:
            run.ended.wait(max(0, until - time.monotonic()))
        return len(runs)


previews = Previews()
