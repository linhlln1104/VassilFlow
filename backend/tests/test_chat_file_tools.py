"""What an agent may do with the files of its chat beyond editing text: run Python on a copy of them, and delete one."""

import io
import json
import os
import subprocess
import sys
import threading
import zipfile
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from _router_auth_helpers import make_authed_test_app
from fastapi.testclient import TestClient
from langchain.tools import ToolRuntime
from pydantic import ValidationError

from vassilflow.config.app_config import AppConfig
from vassilflow.runtime.context_keys import STEP_ROLE_CONTEXT_KEY
from vassilflow.sandbox import delete_tool, deleted_files, project_runner, script_tool
from vassilflow.sandbox.local.local_sandbox import LocalSandbox, PathMapping
from vassilflow.sandbox.project_runner import ScriptResult

IMAGE = "sha256:" + "b" * 64
AREAS = ("workspace", "outputs", "uploads")


def app_config(**checks) -> AppConfig:
    checks = {"environments": [{"name": "office", "image_id": IMAGE, "description": "openpyxl and\n  python-docx"}], "scripts": "office", **checks}
    return AppConfig.model_validate({"sandbox": {"use": "vassilflow.sandbox.local:LocalSandboxProvider"}, "project_checks": checks})


@pytest.fixture
def chat(tmp_path, monkeypatch):
    """A chat on disk with the real sandbox paths; only the container is replaced."""
    from vassilflow.config.paths import get_paths

    monkeypatch.setenv("VASSILFLOW_HOME", str(tmp_path / "home"))
    data = get_paths().sandbox_user_data_dir("t1", user_id="u1")
    for name in AREAS:
        (data / name).mkdir(parents=True)
    (data / "uploads" / "in.zip").write_bytes(b"PK\0archive")
    (data / "uploads" / "secret.pem").write_text("key", encoding="utf-8")
    (data / "workspace" / "n.txt").write_text("1\n2\n", encoding="utf-8")
    sandbox = LocalSandbox("local:u1:t1", path_mappings=[PathMapping(container_path="/mnt/user-data", local_path=str(data))])
    for module in (script_tool, delete_tool):
        monkeypatch.setattr(module, "ensure_sandbox_initialized_async", AsyncMock(return_value=sandbox))
    monkeypatch.setattr(script_tool, "_app_config", AsyncMock(return_value=app_config()))
    state = {"thread_data": {f"{name}_path": str(data / name) for name in AREAS}}
    runtime = ToolRuntime(context={"thread_id": "t1", "user_id": "u1"}, state=state, config={}, stream_writer=lambda _: None, tool_call_id="c1", store=None)

    async def call(tool, **args):
        """As the agent loop calls it, through the tool's own schema: that schema can rename a parameter."""
        assert set(args) <= set(tool.tool_call_schema.model_json_schema()["properties"])
        return await tool.ainvoke({"name": tool.name, "args": {**args, "runtime": runtime}, "id": "c1", "type": "tool_call"})

    return SimpleNamespace(data=data, sandbox=sandbox, runtime=runtime, call=call, monkeypatch=monkeypatch, thread_data=runtime.state["thread_data"])


# -- who may run scripts ------------------------------------------------------------


def test_the_operator_names_the_environment_and_only_chats_and_steps_get_it():
    assert script_tool.script_image({}, app_config()) == IMAGE
    assert script_tool.script_image({"agent_name": "writer", STEP_ROLE_CONTEXT_KEY: "work"}, app_config()) == IMAGE
    assert script_tool.script_libraries({}, app_config()) == "openpyxl and python-docx"
    assert script_tool.script_tools({}, app_config(scripts=None)) == [] and script_tool.script_libraries({}, app_config(scripts=None)) == ""
    for refused in ("is_bootstrap", "is_subagent", "channel_name"):
        assert script_tool.script_tools({refused: "x"}, app_config()) == [] and delete_tool.delete_tools({refused: "x"}, app_config()) == []
    assert [tool.name for tool in delete_tool.delete_tools({}, app_config(scripts=None))] == ["delete_file"]
    with pytest.raises(ValidationError, match="must name one"):
        app_config(scripts="other")


def test_a_reviewer_keeps_run_python_and_loses_delete_file():
    from vassilflow.agents.step_role import tools_for_step

    tools = [script_tool.run_python, delete_tool.delete_file]
    assert [tool.name for tool in tools_for_step(tools, "read")] == ["run_python"]
    assert tools_for_step(tools, "work") == tools


# -- what comes back from a script --------------------------------------------------


def _run_wrapper(chat, tmp_path, code, keep):
    """The code that runs in the container, run on an unpacked copy beside it."""
    data, script = script_tool.capture_with(chat.data, code, chat.thread_data)
    copy = tmp_path / "copy"

    def execute(image, snapshot, cancelled, body, limit):
        with zipfile.ZipFile(io.BytesIO(snapshot)) as archive:
            archive.extractall(copy)
        body = body.removeprefix(project_runner._UNPACK).replace("/tmp/project", copy.as_posix())
        done = subprocess.run([sys.executable, "-c", body], cwd=copy, capture_output=True, timeout=60)
        return project_runner.CommandOutput(done.stdout.decode(), done.returncode)

    chat.monkeypatch.setattr(project_runner, "_execute", execute)
    return project_runner.run_script(IMAGE, data, threading.Event(), script, [], keep)


def test_only_the_named_folder_comes_back(chat, tmp_path):
    (chat.data / "outputs" / "old.txt").write_text("same", encoding="utf-8")
    code = """
import pathlib, zipfile
assert zipfile.is_zipfile('/mnt/user-data/uploads/in.zip') is False and not pathlib.Path('uploads/secret.pem').exists()
assert pathlib.Path('/mnt/user-data/outputs/report').is_dir()
pathlib.Path('outputs/report/a.bin').write_bytes(bytes(range(256)))
pathlib.Path('outputs/top.txt').write_text('x')
pathlib.Path('workspace/n.txt').write_text('changed')
print('ok')
"""
    result = _run_wrapper(chat, tmp_path, code, "outputs/report")
    assert (result.exit_code, result.stdout.strip(), result.stderr) == (0, "ok", "")
    assert result.files == (("outputs/report/a.bin", bytes(range(256))),)
    assert result.lost == ("outputs/top.txt", "workspace/n.txt") and not result.too_much
    told = script_tool.describe_files(result, "/mnt/user-data/outputs/report", new=["/mnt/user-data/outputs/report/a.bin"])
    assert "outputs/top.txt" in told and "/mnt/user-data/outputs/report/a.bin" in told


def test_too_much_output_saves_nothing(chat, tmp_path):
    chat.monkeypatch.setattr(project_runner, "_SCRIPT", project_runner._SCRIPT.replace(f"size > {project_runner.MAX_RESULT_BYTES}", "size > 10"))
    result = _run_wrapper(chat, tmp_path, "open('outputs/a.txt', 'w').write('x' * 11)", "outputs")
    assert result.too_much and result.files == ()
    assert "none was saved" in script_tool.describe_files(result, "/mnt/user-data/outputs")


@pytest.mark.parametrize("report", ["[1]", '["a", "b", [["x", "no base64!"]], false, []]', '["a", "b", 5, false, []]', "{}"])
def test_an_odd_report_is_an_error_and_not_a_file(chat, report):
    chat.monkeypatch.setattr(project_runner, "_execute", lambda *a: project_runner.CommandOutput(project_runner._SCRIPT_MARK + report, 0))
    with pytest.raises(RuntimeError):
        project_runner.run_script(IMAGE, b"", threading.Event(), "x.py", [], "outputs")


def test_the_host_checks_every_file_that_a_container_claims(chat, tmp_path):
    (chat.data / "outputs" / "old.txt").write_text("old", encoding="utf-8")
    (chat.data / "outputs" / "folder").mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("mine", encoding="utf-8")
    os.link(outside, chat.data / "outputs" / "linked.txt")
    bad = [
        *("outputs/../workspace/n.txt", "outputs/../../../x", "/etc/passwd", "C:/x", "outputs\\x", "outputs//x", "workspace/x.txt", "uploads/x", "outputs"),
        *("outputs/.env", "outputs/.git/config", "outputs/a.pem", "outputs/node_modules/x.js", "outputs/CON.txt", "outputs/a:b", "outputs/folder", "outputs/old.txt/x", "outputs/linked.txt"),
    ]
    good = [("outputs/new/a.csv", b"1"), ("outputs/NEW/a.csv", b"2"), ("outputs/old.txt", "từ /tmp/project/outputs/x".encode()), ("outputs/b.bin", b"\0/tmp/project/")]
    new, replaced, refused = script_tool.save_files(chat.data, chat.sandbox, chat.thread_data, "outputs", [*((name, b"bad") for name in bad), *good])
    assert new == ["/mnt/user-data/outputs/new/a.csv", "/mnt/user-data/outputs/b.bin"] and replaced == ["/mnt/user-data/outputs/old.txt"]
    assert refused == [*bad, "outputs/NEW/a.csv"]
    # The copy's own folder means nothing in the chat; bytes stay bytes.
    assert (chat.data / "outputs" / "old.txt").read_text(encoding="utf-8") == "từ /mnt/user-data/outputs/x"
    assert (chat.data / "outputs" / "b.bin").read_bytes() == b"\0/tmp/project/"
    assert outside.read_text(encoding="utf-8") == "mine" and (chat.data / "workspace" / "n.txt").read_text(encoding="utf-8") == "1\n2\n"


@pytest.mark.asyncio
async def test_run_python_takes_code_and_saves_its_files(chat):
    runs = []

    def run(image, snapshot, cancelled, script, args, keep):
        with zipfile.ZipFile(io.BytesIO(snapshot)) as archive:
            runs.append((archive.read(script).decode(), args, keep, sorted(archive.namelist())))
        return ScriptResult(1 if "fail" in args else 0, "done", "", (("outputs/r/a.xlsx", b"PK"),) if keep else (), False, () if keep else ("outputs/r/a.xlsx",))

    chat.monkeypatch.setattr(script_tool, "run_script", run)
    failed = await chat.call(script_tool.run_python, code="print(1)", arguments=["fail"])
    assert failed.status == "error" and "none of its files" in failed.content and not (chat.data / "outputs" / "r").exists()
    done = await chat.call(script_tool.run_python, code="print(1)", save_dir="/mnt/user-data/outputs/r/")
    assert done.status == "success" and done.additional_kwargs[script_tool.SAVED_FILES_KEY] == ["/mnt/user-data/outputs/r/a.xlsx"]
    assert (chat.data / "outputs" / "r" / "a.xlsx").read_bytes() == b"PK"
    code, _, keep, names = runs[-1]
    # Archives are data, keys stay out, and the code itself is no file of the chat.
    assert (code, keep) == ("print(1)", "outputs/r") and "uploads/in.zip" in names and "uploads/secret.pem" not in names
    assert not list(chat.data.rglob("script_*.py"))
    for wrong in ({}, {"code": "1", "path": "/mnt/user-data/workspace/a.py"}, {"code": "1", "save_dir": "/mnt/user-data/uploads"}, {"code": "1", "save_dir": "/mnt/user-data/outputs/../workspace"}, {"code": "1", "save_dir": "/etc"}):
        assert (await chat.call(script_tool.run_python, **wrong)).status == "error"
    assert len(runs) == 2


@pytest.mark.asyncio
async def test_a_step_that_only_reads_leaves_no_file(chat):
    chat.runtime.context[STEP_ROLE_CONTEXT_KEY] = "read"
    kept = []
    chat.monkeypatch.setattr(script_tool, "run_script", lambda *a: kept.append(a[-1]) or ScriptResult(0, "seen", "", (), False, ("outputs/a.txt",)))
    done = await chat.call(script_tool.run_python, code="print(1)")
    assert kept == [None] and "cannot save files" in done.content
    assert (await chat.call(script_tool.run_python, code="print(1)", save_as="/mnt/user-data/outputs/a.txt")).status == "error" and len(kept) == 1


# -- deleting one file --------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_deleted_file_leaves_the_chat_and_comes_back(chat):
    path = "/mnt/user-data/outputs/sub/báo cáo.txt"
    target = chat.data / "outputs" / "sub" / "báo cáo.txt"
    target.parent.mkdir()
    target.write_bytes(b"one")
    assert (await chat.call(delete_tool.delete_file, path=path)).status == "success"
    assert not target.exists()
    [entry] = deleted_files.list_deleted(chat.data)
    assert (entry["path"], entry["size"]) == ("outputs/sub/báo cáo.txt", 3)
    # A newer file of that name wins, and the deleted one stays available.
    target.write_bytes(b"two")
    with pytest.raises(FileExistsError):
        deleted_files.restore(chat.data, entry["id"])
    assert target.read_bytes() == b"two" and deleted_files.list_deleted(chat.data) == [entry]
    target.unlink()
    target.parent.rmdir()
    assert deleted_files.restore(chat.data, entry["id"]) == "outputs/sub/báo cáo.txt"
    assert target.read_bytes() == b"one" and deleted_files.list_deleted(chat.data) == []


@pytest.mark.asyncio
async def test_delete_file_takes_one_plain_file_of_the_chat_only(chat, tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("mine", encoding="utf-8")
    os.link(outside, chat.data / "workspace" / "linked.txt")
    (chat.data / "workspace" / "folder").mkdir()
    refused = [
        "/mnt/user-data/uploads/in.zip",
        "/mnt/user-data/workspace/folder",
        "/mnt/user-data/workspace/linked.txt",
        "/mnt/user-data/workspace/*.txt",
        "/mnt/user-data/workspace/../uploads/in.zip",
        "/mnt/user-data/workspace",
        str(outside),
        "n.txt",
        "/mnt/skills/x",
    ]
    for path in [*refused, "/mnt/user-data/workspace/none.txt"]:
        assert (await chat.call(delete_tool.delete_file, path=path)).status == "error", path
    assert deleted_files.list_deleted(chat.data) == [] and outside.exists() and (chat.data / "uploads" / "in.zip").exists() and (chat.data / "workspace" / "n.txt").exists()


def test_a_tampered_note_restores_nothing(chat):
    entry_id = deleted_files.put_away(chat.data, "workspace/n.txt")
    note = chat.data.parent / "deleted-files" / entry_id / "info.json"
    for path in ("../../x.txt", "uploads/n.txt", "workspace", 5):
        note.write_text(json.dumps({"path": path, "size": 1, "deleted_at": 1}), encoding="utf-8")
        assert deleted_files.list_deleted(chat.data) == []
        with pytest.raises(FileNotFoundError):
            deleted_files.restore(chat.data, entry_id)
    with pytest.raises(FileNotFoundError):
        deleted_files.restore(chat.data, "../" + entry_id)


def test_the_owner_lists_and_restores_through_the_api(chat):
    from contextlib import asynccontextmanager

    from app.gateway.routers import thread_files
    from vassilflow.runtime import ConflictError

    busy = []

    @asynccontextmanager
    async def reserve(thread_id, *, kind, user_id):
        if busy:
            raise ConflictError("busy")
        yield

    entry_id = deleted_files.put_away(chat.data, "workspace/n.txt")
    chat.monkeypatch.setattr(thread_files, "_user_id", lambda request: "u1")
    app = make_authed_test_app()
    app.state.run_manager = SimpleNamespace(reserve_thread_operation=reserve)
    app.include_router(thread_files.router)
    with TestClient(app) as client:
        [file] = client.get("/api/threads/t1/deleted-files").json()["files"]
        assert (file["id"], file["path"], file["size"]) == (entry_id, "/mnt/user-data/workspace/n.txt", len((chat.data.parent / "deleted-files" / entry_id / "content").read_bytes()))
        url = f"/api/threads/t1/deleted-files/{entry_id}/restore"
        busy.append(True)
        answer = client.post(url)
        assert answer.status_code == 409 and answer.json()["detail"]["code"] == "run_in_flight"
        busy.clear()
        (chat.data / "workspace" / "n.txt").write_text("new", encoding="utf-8")
        answer = client.post(url)
        assert answer.status_code == 409 and answer.json()["detail"]["code"] == "name_taken"
        (chat.data / "workspace" / "n.txt").unlink()
        assert client.post(url).json() == {"path": "/mnt/user-data/workspace/n.txt"}
        assert client.post(url).status_code == 404 and client.post("/api/threads/t1/deleted-files/x/restore").status_code == 422
        assert client.get("/api/threads/t1/deleted-files").json() == {"files": []}
    denied = make_authed_test_app(owner_check_passes=False)
    denied.include_router(thread_files.router)
    with TestClient(denied) as client:
        assert client.get("/api/threads/t1/deleted-files").status_code == 404 and client.post(url).status_code == 404
