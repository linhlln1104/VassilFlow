"""Sandbox authorization resolution must stay off the async event loop."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from vassilflow.authz import sandbox_authz
from vassilflow.config.app_config import AppConfig
from vassilflow.config.authorization_config import AuthorizationConfig, AuthorizationProviderConfig
from vassilflow.config.model_config import ModelConfig
from vassilflow.config.sandbox_config import SandboxConfig
from vassilflow.sandbox import tools as sandbox_tools

pytestmark = pytest.mark.asyncio


async def test_reused_async_sandbox_offloads_config_and_provider_resolution(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Config hashing and class discovery stay off-loop; construction does not."""
    probe = tmp_path / "sandbox-authz-probe"
    await asyncio.to_thread(probe.write_text, "probe", encoding="utf-8")

    app_config = AppConfig(
        models=[ModelConfig(name="gpt-4", model="gpt-4", use="langchain_openai:ChatOpenAI")],
        sandbox=SandboxConfig(use="vassilflow.sandbox.local:LocalSandboxProvider"),
        authorization=AuthorizationConfig(
            enabled=True,
            fail_closed=True,
            default_role="user",
            provider=AuthorizationProviderConfig(
                use="vassilflow.authz.rbac:RbacAuthorizationProvider",
                config={"roles": {"user": {"sandbox": {"allow": "*"}}}},
            ),
        ),
    )

    def blocking_config_load():
        probe.read_text(encoding="utf-8")
        return app_config

    discover_provider = sandbox_authz.resolve_authorization_provider_spec

    def blocking_provider_discovery(config):
        probe.read_text(encoding="utf-8")
        return discover_provider(config)

    monkeypatch.setattr(sandbox_authz, "safe_app_config", blocking_config_load)
    monkeypatch.setattr(sandbox_authz, "resolve_authorization_provider_spec", blocking_provider_discovery)

    sandbox = MagicMock()
    sandbox_provider = MagicMock()
    sandbox_provider.get.return_value = sandbox
    monkeypatch.setattr(sandbox_tools, "get_sandbox_provider", lambda: sandbox_provider)
    runtime = SimpleNamespace(
        state={"sandbox": {"sandbox_id": "sbx-existing"}},
        context={"thread_id": "t1", "user_id": "u1", "user_role": "user"},
        config=None,
    )

    assert await sandbox_tools.ensure_sandbox_initialized_async(runtime) is sandbox


@pytest.mark.parametrize("exit_code", [0, 1])
async def test_project_operations_use_scoped_snapshot_off_loop(tmp_path, monkeypatch, exit_code):
    import io
    import json
    import threading
    import zipfile

    from vassilflow.config.paths import Paths
    from vassilflow.config.project_checks_config import ProjectChecksConfig
    from vassilflow.runtime.context_keys import PROJECT_CONTEXT_KEY
    from vassilflow.sandbox import project_tools as project
    from vassilflow.sandbox.local.local_sandbox import LocalSandbox, PathMapping
    from vassilflow.sandbox.sandbox import CommandOutput

    loop_id = threading.get_ident()
    paths = await asyncio.to_thread(Paths, tmp_path)
    await asyncio.to_thread(paths.ensure_thread_dirs, "t1", user_id="u1")
    data = paths.sandbox_user_data_dir("t1", user_id="u1")
    output = data / "outputs"
    source = output / "Demo"
    await asyncio.to_thread(source.mkdir)
    for name in ("test_demo.py", ".env", "private.pem", ".gitignore", ".env.example", "local.db"):
        await asyncio.to_thread((source / name).write_bytes, b"content")
    sandbox = LocalSandbox("local:u1:t1", [PathMapping("/mnt/user-data/outputs", str(output))])
    # A run carries its own config, and this one has no project checks.
    owner = {"thread_id": "t1", "user_id": "u1", PROJECT_CONTEXT_KEY: {"project_id": "p1"}, "app_config": SimpleNamespace(project_checks=ProjectChecksConfig())}
    runtime = SimpleNamespace(state={"sandbox": {"sandbox_id": sandbox.id}, "thread_data": {area + "_path": str(data / area) for area in ["outputs", "workspace", "uploads"]}}, context=owner, config=None, tool_call_id="tool-test")
    env = "VASSILFLOW_PROJECT_TEST_RUNNERS"
    image = "sha256:" + "b" * 64
    monkeypatch.setenv(env, json.dumps([{"user_id": "u1", "project_id": "p1", "image_id": image}]))
    monkeypatch.setattr(project, "get_paths", lambda: paths)
    checks = []
    provider = MagicMock()
    provider.get_scoped.return_value = sandbox
    provider.get.return_value = sandbox
    monkeypatch.setattr(sandbox_tools, "get_sandbox_provider", lambda: provider)

    async def authorize(**kwargs):
        checks.append(kwargs["context"]["thread_id"])

    monkeypatch.setattr(sandbox_tools, "authorize_sandbox_execution_async", authorize)
    ran = []

    def run(image_id, snapshot, cancelled):
        ran.append((threading.get_ident(), image_id, snapshot))
        return CommandOutput("Error: printed by test", exit_code)

    monkeypatch.setattr(project, "run_pytest", run)
    path = "/mnt/user-data/outputs/Demo"
    result = await project.run_project_tests.coroutine(runtime, path)
    assert result.status == ("error" if exit_code else "success"), result.content
    assert result.additional_kwargs[sandbox_tools.TOOL_META_KEY]["exit_code"] == exit_code
    assert checks == ["t1"] and len(ran) == 1 and ran[0][0] != loop_id and ran[0][1] == image
    with zipfile.ZipFile(io.BytesIO(ran[0][2])) as archive:
        assert set(archive.namelist()) == {"test_demo.py", ".env.example", ".gitignore"}
    packed = await project.export_project_zip.coroutine(runtime, path)
    assert packed.status == "success", packed.content
    archives = await asyncio.to_thread(lambda: list(output.glob("*.zip")))
    assert len(archives) == 1 and archives[0].name in packed.content

    def read_export():
        with zipfile.ZipFile(archives[0]) as exported:
            return set(exported.namelist()), exported.read("test_demo.py")

    assert await asyncio.to_thread(read_export) == ({"test_demo.py", ".env.example", ".gitignore"}, b"content")
    for unsafe in ("C:/Users/other", "/mnt/user-data/uploads/Demo", path + "/..", path + "/a:b", path + "/.git"):
        denied = await project.run_project_tests.coroutine(runtime, unsafe)
        assert denied.status == "error" and denied.additional_kwargs[sandbox_tools.TOOL_META_KEY]["error_type"] == "permission"
    runtime.state["thread_data"]["outputs_path"] = str(tmp_path / "other")
    assert (await project.run_project_tests.coroutine(runtime, path)).status == "error"
    monkeypatch.delenv(env)
    assert (await project.run_project_tests.coroutine(runtime, path)).status == "error"
    assert len(ran) == 1


@pytest.mark.parametrize("decision", ["approve", "reject", "edit", "approve_thread", "stale", "cancel", "changed_project", "timeout"])
async def test_windows_operations_require_a_fresh_matching_live_answer(tmp_path, monkeypatch, decision):
    import io
    import threading
    import zipfile

    from vassilflow.approvals.runtime import ApprovalRuntime
    from vassilflow.approvals.store import ApprovalStore
    from vassilflow.config.paths import Paths
    from vassilflow.runtime.context_keys import PROJECT_CONTEXT_KEY
    from vassilflow.sandbox import project_tools, project_windows
    from vassilflow.sandbox.local.local_sandbox import LocalSandbox, PathMapping

    paths = await asyncio.to_thread(Paths, tmp_path)
    await asyncio.to_thread(paths.ensure_thread_dirs, "t1", user_id="u1")
    data = paths.sandbox_user_data_dir("t1", user_id="u1")
    source = data / "outputs" / "demo.txt"
    await asyncio.to_thread(source.write_bytes, b"original")
    sandbox = LocalSandbox("local:u1:t1", [PathMapping("/mnt/user-data/outputs", str(data / "outputs"))])
    store = ApprovalStore()
    record = SimpleNamespace(ownership_lost=False, abort_event=asyncio.Event())
    bridge = ApprovalRuntime(store, scope=("u1", "t1", "incarnation"), run_id="r", mode="full", record=record, timeout=0.1 if decision == "timeout" else 4)
    ctx = {"thread_id": "t1", "user_id": "u1", "run_id": "r", PROJECT_CONTEXT_KEY: {"project_id": "p1"}}
    runtime = SimpleNamespace(context=ctx, state={"sandbox": {"sandbox_id": sandbox.id}, "thread_data": {area + "_path": str(data / area) for area in ("outputs", "workspace", "uploads")}}, tool_call_id="c1", config=None)
    monkeypatch.setattr(project_tools, "get_paths", lambda: paths)
    monkeypatch.setattr(project_windows, "windows_project_owner", lambda uid: uid == "u1")

    async def initialized(runtime):
        return sandbox

    monkeypatch.setattr(project_windows, "ensure_sandbox_initialized_async", initialized)
    calls = []

    def capture(archive, target, cancelled):
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            calls.append((threading.get_ident(), z.read("demo.txt")))
        return "ok"

    monkeypatch.setattr(project_windows, "_publish", capture)
    path = "/mnt/user-data/outputs/demo.txt"
    publish = project_windows.publish_to_desktop.coroutine
    assert (await publish(runtime, path)).status == "error"
    ctx["__tool_approval_runtime"] = bridge
    assert (await project_windows.windows_project_command.coroutine(runtime, path, "dir C:/")).status == "error"
    assert (await publish(runtime, "/mnt/user-data/outputs/../bad")).status == "error"
    assert not store.rows
    task = asyncio.create_task(publish(runtime, path))
    async with asyncio.timeout(3):
        while not store.rows:
            assert not task.done(), task.result().content
            await asyncio.sleep(0.01)
    row = next(iter(store.rows.values()))
    assert not calls and row["payload"]["allowed_decisions"] == ["approve", "reject"]
    assert row["payload"]["actions"][0]["args"]["files"] == 1
    await asyncio.to_thread(source.write_bytes, b"changed after approval request")
    if decision == "cancel":
        record.abort_event.set()
    elif decision == "changed_project":
        ctx[PROJECT_CONTEXT_KEY]["project_id"] = "other"
    if decision != "timeout":
        item = {"request_id": row["request_id"], "tool_call_id": "bad" if decision == "stale" else "c1", "option_id": decision if decision in ("reject", "edit", "approve_thread") else "approve"}
        await store.decide(row["request_id"], {"responses": [item]}, scope=bridge.scope, fingerprint=row["fingerprint"])
    result = await task
    if decision == "approve":
        assert result.status == "success", result.content
        assert len(calls) == 1 and calls[0][0] != threading.get_ident() and calls[0][1] == b"original"
        assert row["status"] == "consumed"
        assert not await bridge.has_grant(row["fingerprint"])
    else:
        assert result.status == "error" and not calls
    await bridge.close()
