"""Keeping a thread's program running for its owner: what is found, how it is used, and who may reach it.

The container and the browser are stand-ins here. ``test_sandbox_tools_security.py``
holds the live test that no page reaches a network.
"""

import asyncio
import os
import threading
import time
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from _router_auth_helpers import call_unwrapped
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.gateway import stream_auth
from app.gateway.routers import project_preview as routes
from vassilflow.sandbox import project_preview as preview
from vassilflow.sandbox.project_browser import ProgramError
from vassilflow.sandbox.project_checks import Site, list_sites
from vassilflow.sandbox.project_runner import CapacityError

IMAGE = "sha256:" + "1" * 64
SHOP = Site("workspace/shop", "main:app", ("/",))


def _write(home, files, age=0):
    for name, text in files.items():
        path = home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        then = time.time() - age
        os.utime(path, (then, then))


def _names(home, entry=None):
    return [(site.folder, site.entry, *site.pages) for site in list_sites(home, entry)]


def test_every_program_and_page_of_a_thread_can_be_picked(tmp_path):
    app = "from fastapi import FastAPI\napp = FastAPI()\n"
    assert _names(tmp_path) == []
    _write(tmp_path, {"workspace/shop/app/__init__.py": "", "workspace/shop/app/main.py": app, "workspace/shop/tests/test_a.py": app, "workspace/shop/app/static/index.html": "<p>part of the program</p>"}, age=60)
    _write(tmp_path, {"workspace/other/server.py": "from starlette.applications import Starlette\nsite = Starlette()\n"})
    _write(tmp_path, {"outputs/web/index.html": "<h1>x</h1>", "outputs/web/docs/more.html": "<p>y</p>", "workspace/tpl/index.html": "{{ name }}", "workspace/vite/index.html": "<div id=root>", "workspace/vite/package.json": "{}"}, age=30)
    _write(tmp_path, {"outputs/one/old.html": "a"}, age=90)
    _write(tmp_path, {"outputs/one/new.html": "b"}, age=10)
    found = _names(tmp_path)
    assert found == [
        ("workspace/other", "server:site", "/"),
        ("workspace/shop", "app.main:app", "/"),
        ("outputs/one", "static", "/new.html"),
        ("outputs/web", "static", "/index.html"),
    ]
    # The project's own setting comes first, also when the code alone does not show it.
    _write(tmp_path, {"workspace/own/run.py": "from kit import build\nweb = build()\n"})
    assert _names(tmp_path, "run:web") == [("workspace/own", "run:web", "/"), *found]
    assert _names(tmp_path, "app.main:app")[0] == ("workspace/shop", "app.main:app", "/")
    assert len(_names(tmp_path, "app.main:app")) == 4


class _Page:
    """Records what is done on the page, on the loop that runs it."""

    def __init__(self):
        self.done, self.handlers = [], {}
        self.main_frame, self.url = object(), "http://localhost:8000/"
        self.mouse = SimpleNamespace(move=self._note("move"), down=self._note("down"), up=self._note("up"), wheel=self._note("wheel"))
        self.keyboard = SimpleNamespace(type=self._note("type"), insert_text=self._note("insert"), press=self._note("press"))
        self.select = None
        for name in ("goto", "reload", "go_back", "go_forward", "set_viewport_size"):
            setattr(self, name, self._note(name))

    def _note(self, name):
        async def call(*args, **kwargs):
            self.done.append((name, *args, *(kwargs[key] for key in ("button", "click_count") if key in kwargs)))

        return call

    def on(self, event, handler):
        self.handlers[event] = handler

    async def title(self):
        return "Shop"

    async def screenshot(self, **kwargs):
        return b"picture"

    async def evaluate(self, script, *args):
        return {"tag": "button", "selector": "button#b", "text": "  Save\n now ", "rect": [128, 80, 64, 40]}

    async def evaluate_handle(self, script, *args):
        return SimpleNamespace(as_element=lambda: self.select)


class _Cast:
    def __init__(self, page):
        self.page, self.sent = page, page.done

    def on(self, event, handler):
        self.page.handlers[event] = handler

    async def send(self, method, params=None):
        if method != "Page.screencastFrameAck":
            self.sent.append((method,))


@pytest.fixture
def world(monkeypatch):
    """Programs that start at once, or as ``start`` says, in a browser that takes notes."""
    page = _Page()
    program = SimpleNamespace(ended=False, report=lambda: (program.gone, "said"), log=lambda: "said", gone=False)
    made = SimpleNamespace(page=page, program=program, start=lambda: None, containers=0)

    @contextmanager
    def run_program(image, snapshot, entry, cancelled, limit):
        made.start()
        assert limit > preview.IDLE
        made.containers += 1
        try:
            yield program
        finally:
            made.containers -= 1

    @contextmanager
    def proxy(program):
        yield 1

    def run_browser(channel, port, cancelled, use, started, limit):
        async def session():
            async def new_page():
                return page

            async def new_cdp_session(_page):
                return _Cast(page)

            task = asyncio.ensure_future(use(SimpleNamespace(new_page=new_page, new_cdp_session=new_cdp_session)))
            while not task.done():
                await asyncio.wait({task}, timeout=0.02)
                if cancelled.is_set() and not task.done():
                    task.cancel()
                    raise InterruptedError
            return await task

        return asyncio.run(session())

    monkeypatch.setattr(preview, "_program", run_program)
    monkeypatch.setattr(preview, "_proxy", proxy)
    monkeypatch.setattr(preview, "_run_browser", run_browser)
    made.runs = preview.Previews()
    made.begin = lambda user="u", site=SHOP: made.runs.start(user, "t", site, image=IMAGE, channel="chrome", capture=lambda: b"zip")
    yield made
    made.runs.close()


def _until(condition):
    until = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < until
        time.sleep(0.01)


def test_the_owner_sees_the_page_and_uses_it(world):
    pytest.importorskip("playwright")
    run, seen = world.begin(), []
    leave = run.watch(seen.append)
    _until(lambda: run.state == "running" and b"picture" in seen)
    assert ("goto", "http://localhost:8000/") in world.page.done and ("Page.startScreencast",) in world.page.done

    world.page.done.clear()
    for event in (
        {"type": "down", "nx": 0.5, "ny": 0.5, "button": 0, "clicks": 2},
        {"type": "up", "nx": 0.5, "ny": 0.5, "button": 0, "clicks": 2},
        {"type": "text", "text": "ế"},
        {"type": "text", "text": "x" * 21},
        {"type": "key", "key": "Control+A"},
        # Nothing that comes in is trusted.
        {"type": "key", "key": "Enter+; rm"},
        {"type": "text", "text": 5},
        {"type": "wheel", "nx": "x", "ny": float("nan"), "dx": None, "dy": 1e99},
        {"type": "unknown"},
        {"type": "navigate", "path": "file:///etc/passwd"},
        {"type": "size", "width": 99999, "height": 1},
    ):
        run.send(event)
    _until(lambda: ("set_viewport_size", {"width": 1920, "height": 320}) in world.page.done)
    assert [note for note in world.page.done if note[0] not in ("Page.startScreencast", "Page.stopScreencast")] == [
        ("move", 640.0, 400.0),
        ("down", "left", 2),
        ("move", 640.0, 400.0),
        ("up", "left", 2),
        ("type", "ế"),
        ("insert", "x" * 21),
        ("press", "Control+A"),
        ("move", 0.0, 0.0),
        ("wheel", -1e5, 1e5),
        ("goto", "http://localhost:8000/file:///etc/passwd"),
        ("set_viewport_size", {"width": 1920, "height": 320}),
    ]

    run.send({"type": "size", "width": 1280, "height": 800})
    run.send({"type": "point", "nx": 0.1, "ny": 0.1, "pick": True})
    _until(lambda: any(isinstance(message, dict) and message["type"] == "element" for message in seen))
    assert seen[-1] == {"type": "element", "pick": True, "element": {"tag": "button", "selector": "button#b", "text": "Save now", "rect": [0.1, 0.1, 0.05, 0.05], "path": "/"}}
    assert run.output() == ("said", [])

    leave()
    _until(lambda: world.page.done[-1] == ("Page.stopScreencast",))
    run.stop()
    assert run.ended.wait(5) and run.status()["reason"] == "stopped" and world.containers == 0


def test_a_list_and_a_question_of_the_page_reach_the_owner(world):
    pytest.importorskip("playwright")
    run, seen = world.begin(), []
    run.watch(seen.append)
    _until(lambda: run.state == "running")
    chosen = AsyncMock()
    chosen.evaluate.return_value = {"options": [{"label": "One", "disabled": False}], "selected": 0, "rect": [0, 0, 128, 80]}
    world.page.select = chosen
    run.send({"type": "down", "nx": 0, "ny": 0, "button": 0, "clicks": 1})
    _until(lambda: any(isinstance(message, dict) and message["type"] == "choices" for message in seen))
    assert not any(note[0] == "down" for note in world.page.done)
    run.send({"type": "choose", "index": 0})
    _until(lambda: chosen.select_option.await_count == 1)
    chosen.select_option.assert_awaited_with(index=0)

    question = SimpleNamespace(type="prompt", message="Name?", default_value="A", accept=AsyncMock(), dismiss=AsyncMock())
    run._loop.call_soon_threadsafe(world.page.handlers["dialog"], question)
    asked = {"type": "dialog", "kind": "prompt", "message": "Name?", "value": "A"}
    _until(lambda: asked in seen)
    # Somebody who comes back finds the open question.
    late = []
    run.watch(late.append)
    _until(lambda: asked in late)
    run.send({"type": "dialog", "accept": True, "text": "B"})
    _until(lambda: question.accept.await_count == 1)
    question.accept.assert_awaited_with("B")


def test_a_run_says_why_it_ended(world, monkeypatch):
    pytest.importorskip("playwright")

    def fail(error):
        def start():
            raise error

        return start

    for error, reason in ((ProgramError("NameError: x"), "start"), (TimeoutError(), "slow"), (OverflowError(), "too_large"), (PermissionError(), "files"), (ValueError(), "failed")):
        world.start = fail(error)
        run = world.begin()
        assert run.ended.wait(5) and run.status()["reason"] == reason
        if reason == "start":
            assert run.output()[0] == "NameError: x"

    world.start = lambda: None
    first = world.begin()
    _until(lambda: first.state == "running")
    second = world.begin()
    assert first.ended.wait(5) and first.reason == "replaced" and world.runs.of("u") is second
    _until(lambda: second.state == "running")
    assert world.containers == 1

    # Programs of other users stay as they are, up to a limit for the machine.
    others = [world.begin(user) for user in ("v", "w")]
    with pytest.raises(CapacityError):
        world.begin("x")
    _until(lambda: all(run.state == "running" for run in others))
    monkeypatch.setattr(preview, "IDLE", 0)
    assert second.ended.wait(5) and second.reason == "idle"
    assert world.runs.close() >= 0 and world.containers == 0


def _config(browser="chrome", environments=1):
    named = [SimpleNamespace(name="env", image_id=IMAGE)][:environments]
    return SimpleNamespace(project_checks=SimpleNamespace(environments=named, browser=browser, image=lambda name: IMAGE if name == "env" else None), sandbox=SimpleNamespace(use="vassilflow.sandbox.local:LocalSandboxProvider"))


def _request(project=None):
    threads = SimpleNamespace(get=AsyncMock(return_value={"project_id": "p" if project else None, "user_id": "u"}))
    state = SimpleNamespace(thread_store=threads, project_repo=SimpleNamespace(get=AsyncMock(return_value=project)))
    return SimpleNamespace(app=SimpleNamespace(state=state), state=SimpleNamespace(auth=SimpleNamespace(user=SimpleNamespace(id="u"))), cookies={}, headers={}, _vassilflow_test_bypass_auth=True)


@pytest.mark.asyncio
async def test_the_routes_start_only_what_the_server_found(tmp_path, monkeypatch):
    app = "from fastapi import FastAPI\napp = FastAPI()\n"
    _write(tmp_path, {"workspace/shop/main.py": app, "outputs/page.html": "<p>x</p>"})
    current = SimpleNamespace(run=None)
    started = []

    def start(user_id, thread_id, site, *, image, channel, capture):
        started.append((user_id, thread_id, site.folder, site.entry, image, channel, len(capture()) > 0))
        current.run = preview.Preview(user_id, thread_id, site)
        return current.run

    monkeypatch.setattr(routes, "previews", SimpleNamespace(of=lambda user_id: current.run, start=start))
    monkeypatch.setattr(routes, "get_paths", lambda: SimpleNamespace(sandbox_user_data_dir=lambda thread_id, user_id: tmp_path))
    monkeypatch.setattr(routes, "browser_multi_worker_error", lambda: None)
    monkeypatch.setattr(routes, "page_browser", lambda config: config.project_checks.browser)

    for config, lack in ((_config(environments=0), "environment"), (_config(browser=None), "browser")):
        monkeypatch.setattr(routes, "get_app_config", lambda config=config: config)
        found = await call_unwrapped(routes.get_preview, thread_id="t", request=_request())
        assert found.lacks == lack and found.programs == []
        with pytest.raises(HTTPException) as refused:
            await call_unwrapped(routes.start_preview, thread_id="t", request=_request(), body=None)
        assert refused.value.status_code == 409

    monkeypatch.setattr(routes, "get_app_config", _config)
    found = await call_unwrapped(routes.get_preview, thread_id="t", request=_request())
    assert [(one.folder, one.entry) for one in found.programs] == [("workspace/shop", "main:app"), ("outputs", "static")]
    with pytest.raises(HTTPException) as unknown:
        await call_unwrapped(routes.start_preview, thread_id="t", request=_request(), body=routes.PreviewProgram(folder="..", entry="static"))
    assert unknown.value.status_code == 404
    run = await call_unwrapped(routes.start_preview, thread_id="t", request=_request(), body=None)
    assert run.state == "starting" and started == [("u", "t", "workspace/shop", "main:app", IMAGE, "chrome", True)]

    # What the agent writes after the copy was taken is told, so that nobody judges the old version.
    assert not (await call_unwrapped(routes.get_preview, thread_id="t", request=_request())).outdated
    _write(tmp_path, {"workspace/shop/main.py": app + "# new\n"})
    assert (await call_unwrapped(routes.get_preview, thread_id="t", request=_request())).outdated
    assert not (await call_unwrapped(routes.get_preview, thread_id="other", request=_request())).outdated

    # A run of another thread is visible, and only its own thread can end it.
    assert (await call_unwrapped(routes.get_preview, thread_id="other", request=_request())).run.thread_id == "t"
    await call_unwrapped(routes.stop_preview, thread_id="other", request=_request())
    assert not current.run._cancelled.is_set()
    assert (await call_unwrapped(routes.get_preview_output, thread_id="other", request=_request())).log == ""
    await call_unwrapped(routes.stop_preview, thread_id="t", request=_request())
    assert current.run._cancelled.is_set()


def test_the_stream_belongs_to_the_owner_and_to_one_run(monkeypatch):
    run = preview.Preview("u", "thread-1", SHOP)
    monkeypatch.setattr(routes, "previews", SimpleNamespace(of=lambda user_id: run if user_id == "u" else None))
    app = FastAPI()
    app.include_router(routes.router)
    app.state.thread_store = SimpleNamespace(get=AsyncMock(return_value={"user_id": "u"}))
    address = "/api/threads/thread-1/preview/stream?run="
    with TestClient(app) as client:
        for user, asked in ((None, run.id), (SimpleNamespace(id="u", system_role="user"), "another"), (SimpleNamespace(id="v", system_role="user"), run.id)):
            with patch.object(stream_auth, "_authenticate_ws", AsyncMock(return_value=user)), pytest.raises(WebSocketDisconnect) as closed, client.websocket_connect(address + asked):
                pass
            assert closed.value.code == (4401 if user is None else 4404)
        got = threading.Event()
        run.send = MagicMock(side_effect=lambda event: got.set() if event.get("type") == "text" else None)
        with patch.object(stream_auth, "_authenticate_ws", AsyncMock(return_value=SimpleNamespace(id="u", system_role="user"))), client.websocket_connect(address + run.id) as ws:
            assert ws.receive_json()["state"] == "starting"
            run._tell(b"picture")
            assert ws.receive_bytes() == b"picture"
            for text in ("not json", "[]", '{"type": "text", "text": "a"}'):
                ws.send_text(text)
            assert got.wait(5)
            run.state, run.reason = "ended", "idle"
            run._tell({"type": "state", **run.status()})
            assert ws.receive_json()["reason"] == "idle"
            with pytest.raises(WebSocketDisconnect):
                ws.receive_json()
        assert run._viewers == set()
