from __future__ import annotations

import asyncio
import shutil
from types import SimpleNamespace

import pytest
from langchain_core.messages import ToolMessage
from pydantic import ValidationError

from vassilflow.agents.middlewares import write_check_middleware as module
from vassilflow.agents.middlewares.tool_result_meta import TOOL_META_KEY
from vassilflow.agents.middlewares.write_check_middleware import WRITE_CHECK_KEY, WriteCheckMiddleware, check_source, local_references
from vassilflow.config.write_check_config import WriteCheckConfig
from vassilflow.runtime.runs.verification import RUN_EVIDENCE_CONTEXT_KEY, blocking_verification_summary, build_run_verification, is_budget_stop, verification_without_evidence

requires_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")


def _runtime() -> SimpleNamespace:
    return SimpleNamespace(context={"thread_id": "thread-1", "run_id": "run-1"})


def _request(name: str, args: dict, runtime: SimpleNamespace) -> SimpleNamespace:
    return SimpleNamespace(tool_call={"name": name, "args": args, "id": "call-1"}, runtime=runtime)


def _ok(content: str = "OK", **meta) -> ToolMessage:
    message = ToolMessage(content=content, tool_call_id="call-1")
    if meta:
        message.additional_kwargs[TOOL_META_KEY] = meta
    return message


@pytest.fixture
def files(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    store: dict[str, str] = {}

    def read(_runtime, path: str) -> str:
        if path not in store:
            raise FileNotFoundError(path)
        return store[path]

    monkeypatch.setattr("vassilflow.sandbox.tools.read_current_file_content", read)
    return store


def _write(middleware: WriteCheckMiddleware, runtime, files: dict[str, str], path: str, content: str, *, result: ToolMessage | None = None) -> ToolMessage:
    files[path] = content
    return middleware.wrap_tool_call(_request("write_file", {"path": path, "content": content}, runtime), lambda _request: result or _ok())


def _evidence(runtime) -> dict:
    return runtime.context[RUN_EVIDENCE_CONTEXT_KEY]


# -- syntax checks ------------------------------------------------------------------


def test_python_and_json_are_checked_in_process() -> None:
    config = WriteCheckConfig()
    assert check_source("/w/a.py", "x = 1\n", config) == (True, None, "python")
    ok, error, checker = check_source("/w/a.py", "def f(:\n", config)
    assert (ok, checker) == (False, "python") and error.startswith("line 1: SyntaxError")
    ok, error, checker = check_source("/w/a.json", '{"a": }', config)
    assert (ok, checker) == (False, "json") and "JSONDecodeError" in error


def test_unknown_kinds_and_large_files_are_not_checked() -> None:
    config = WriteCheckConfig(max_file_bytes=10)
    assert check_source("/w/readme.md", "# x", config) == (None, None, None)
    assert check_source("/w/a.py", "x = 1  # long enough", config) == (None, "too_large", None)


@requires_node
@pytest.mark.parametrize(
    ("path", "content"),
    [
        ("/w/app.js", "const a = 1;\nfunction f() { return a; }\n"),
        ("/w/mod.js", "import { x } from './x.js';\nexport const y = x;\n"),
        ("/w/mod.mjs", "export default 1;\n"),
        ("/w/lib.cjs", "module.exports = { a: 1 };\n"),
    ],
)
def test_valid_javascript_parses(path: str, content: str) -> None:
    assert check_source(path, content, WriteCheckConfig()) == (True, None, "node")


@requires_node
def test_broken_javascript_reports_the_line_without_running_it(tmp_path) -> None:
    marker = tmp_path / "ran.txt"
    content = f"require('fs').writeFileSync({str(marker)!r}, 'x');\nconst = 5;\nconst ok = 1;\n"
    ok, error, checker = check_source("/w/app.js", content, WriteCheckConfig())
    assert (ok, checker) == (False, "node")
    assert error.startswith("line 2:") and "SyntaxError" in error
    assert not marker.exists()


def test_javascript_is_unchecked_when_node_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "_node_path", None)
    assert check_source("/w/app.js", "function (", WriteCheckConfig()) == (None, "node_unavailable", None)
    assert check_source("/w/app.js", "function (", WriteCheckConfig(javascript=False)) == (None, None, None)


# -- middleware ---------------------------------------------------------------------


def test_a_broken_write_stays_written_and_the_model_is_told(files) -> None:
    middleware, runtime = WriteCheckMiddleware(), _runtime()
    result = _write(middleware, runtime, files, "/w/a.py", "def f(:\n")
    assert result.status != "error"
    assert "[Write check] /w/a.py does not parse (python): line 1" in result.content
    assert result.additional_kwargs[WRITE_CHECK_KEY]["ok"] is False
    assert _evidence(runtime)["checks"]["/w/a.py"]["ok"] is False

    fixed = _write(middleware, runtime, files, "/w/a.py", "def f():\n    return 1\n")
    assert "[Write check]" not in fixed.content
    assert _evidence(runtime)["checks"]["/w/a.py"]["ok"] is True


def test_str_replace_checks_the_whole_file_after_the_edit(files) -> None:
    middleware, runtime = WriteCheckMiddleware(), _runtime()
    files["/w/cfg.json"] = '{"a": 1,}'
    result = middleware.wrap_tool_call(_request("str_replace", {"path": "/w/cfg.json", "old_str": "1", "new_str": "2"}, runtime), lambda _r: _ok())
    assert "does not parse (json)" in result.content


def test_failed_writes_and_unreadable_files_are_not_checked(files) -> None:
    middleware, runtime = WriteCheckMiddleware(), _runtime()
    failed = ToolMessage(content="Error: denied", tool_call_id="call-1", status="error")
    _write(middleware, runtime, files, "/w/a.py", "def f(:\n", result=failed)
    assert RUN_EVIDENCE_CONTEXT_KEY not in runtime.context or not _evidence(runtime)["writes"]

    result = middleware.wrap_tool_call(_request("write_file", {"path": "/w/gone.py", "content": "x"}, runtime), lambda _r: _ok())
    assert "[Write check]" not in result.content
    assert "/w/gone.py" in _evidence(runtime)["writes"] and "/w/gone.py" not in _evidence(runtime)["checks"]


def test_disabled_middleware_records_nothing(files) -> None:
    middleware, runtime = WriteCheckMiddleware(WriteCheckConfig(enabled=False)), _runtime()
    result = _write(middleware, runtime, files, "/w/a.py", "def f(:\n")
    assert result.content == "OK" and RUN_EVIDENCE_CONTEXT_KEY not in runtime.context


def test_async_path_checks_too(files) -> None:
    middleware, runtime = WriteCheckMiddleware(), _runtime()
    files["/w/a.py"] = "def f(:\n"

    async def handler(_request):
        return _ok()

    result = asyncio.run(middleware.awrap_tool_call(_request("write_file", {"path": "/w/a.py", "content": "x"}, runtime), handler))
    assert "does not parse" in result.content


@pytest.mark.parametrize(
    ("command", "output", "outcome"),
    [
        ("cd /w && python -m pytest -q", "3 passed in 0.1s", "passed"),
        ("pytest tests/", "1 failed, 2 passed in 0.3s", "failed"),
        ("npm test", "Tests: 4 passed, 4 total", "passed"),
        ("ls -la", "3 passed", None),
        ("echo pytest", "", None),
    ],
)
def test_bash_test_runs_are_recorded_from_their_output(command: str, output: str, outcome: str | None) -> None:
    middleware, runtime = WriteCheckMiddleware(), _runtime()
    middleware.wrap_tool_call(_request("bash", {"command": command}, runtime), lambda _r: _ok(output, exit_code=0 if outcome != "failed" else 1))
    tests = runtime.context.get(RUN_EVIDENCE_CONTEXT_KEY, {}).get("tests", [])
    assert [t["outcome"] for t in tests] == ([outcome] if outcome else [])


def test_a_failing_test_command_counts_as_failed() -> None:
    middleware, runtime = WriteCheckMiddleware(), _runtime()
    error = ToolMessage(content="ImportError", tool_call_id="call-1", status="error")
    middleware.wrap_tool_call(_request("bash", {"command": "pytest -q"}, runtime), lambda _r: error)
    assert [t["outcome"] for t in _evidence(runtime)["tests"]] == ["failed"]


def test_test_tools_report_through_their_exit_code() -> None:
    middleware, runtime = WriteCheckMiddleware(), _runtime()
    middleware.wrap_tool_call(_request("run_project_tests", {}, runtime), lambda _r: _ok("...", exit_code=0))
    middleware.wrap_tool_call(_request("run_project_tests", {}, runtime), lambda _r: _ok("...", exit_code=2))
    middleware.wrap_tool_call(_request("run_project_tests", {}, runtime), lambda _r: _ok("no code"))
    assert [t["outcome"] for t in _evidence(runtime)["tests"]] == ["passed", "failed"]


def test_files_of_a_script_count_as_writes_and_a_deleted_one_is_forgotten(files) -> None:
    middleware, runtime = WriteCheckMiddleware(WriteCheckConfig(enabled=True)), _runtime()
    _write(middleware, runtime, files, "/mnt/user-data/outputs/broken.py", "def f(:")
    middleware.wrap_tool_call(_request("run_project_tests", {}, runtime), lambda _request: _ok(exit_code=0))
    saved = _ok(exit_code=0)
    saved.additional_kwargs["saved_files"] = ["/mnt/user-data/outputs/a.xlsx"]
    middleware.wrap_tool_call(_request("run_python", {"code": "x"}, runtime), lambda _request: saved)
    report = build_run_verification(status="success", stop_reason=None, evidence=_evidence(runtime))
    assert report["files_written"] == 2 and report["files_failing_count"] == 1
    middleware.wrap_tool_call(_request("delete_file", {"path": "/mnt/user-data/outputs/broken.py"}, runtime), lambda _request: _ok())
    report = build_run_verification(status="success", stop_reason=None, evidence=_evidence(runtime))
    # The earlier tests say nothing about the files as they are now.
    assert report["files_failing_count"] == 0 and report["verdict"] == "unverified"


def test_config_rejects_booleans_for_numbers() -> None:
    with pytest.raises(ValidationError):
        WriteCheckConfig(timeout_seconds=True)
    with pytest.raises(ValidationError):
        WriteCheckConfig(max_file_bytes=False)


# -- local references -------------------------------------------------------------


def test_page_references_are_resolved_against_the_page() -> None:
    page = """<link rel="stylesheet" href="css/a.css?v=2">
<!-- <script src="old.js"></script> -->
<script src="js/app.js"></script><script src="https://cdn.example/x.js"></script>
<img src="/root.png"><img src="{{ logo }}"><a href="other.html">x</a><img src="../shared/logo.png">"""
    assert local_references("/w/site/index.html", page) == ["/w/site/css/a.css", "/w/site/js/app.js", "/w/shared/logo.png"]


def test_module_imports_with_an_extension_are_references() -> None:
    module = 'import {a} from "./ui.js";\nimport "../vendor/x.mjs";\nconst m = await import("./lazy.js");\nimport z from "react";\nimport y from "./bundled";\n'
    assert local_references("/w/site/js/app.js", module) == ["/w/site/js/ui.js", "/w/site/vendor/x.mjs", "/w/site/js/lazy.js"]
    assert local_references("/w/site/readme.md", "[x](./a.js)") == []


def test_a_missing_reference_is_reported_until_the_file_exists(files) -> None:
    middleware, runtime = WriteCheckMiddleware(), _runtime()
    files["/w/site/css/a.css"] = "body {}"
    page = '<link rel="stylesheet" href="css/a.css"><script src="js/app.js"></script><script src="js/views.js"></script>'
    result = _write(middleware, runtime, files, "/w/site/index.html", page)
    assert "[Write check] /w/site/index.html refers to files that do not exist: /w/site/js/app.js, /w/site/js/views.js" in result.content

    _write(middleware, runtime, files, "/w/site/js/app.js", "const a = 1;\n")
    files["/w/site/js/views.js"] = "x"  # created through another tool, found on the next page check
    payload = build_run_verification(status="success", stop_reason=None, evidence=_evidence(runtime))
    assert payload["missing_references"] == [{"path": "/w/site/index.html", "missing": "/w/site/js/views.js"}]

    again = _write(middleware, runtime, files, "/w/site/index.html", page)
    assert "refers to files" not in again.content
    assert build_run_verification(status="success", stop_reason=None, evidence=_evidence(runtime))["missing_references_count"] == 0


def test_reference_checks_can_be_disabled(files) -> None:
    middleware, runtime = WriteCheckMiddleware(WriteCheckConfig(references=False)), _runtime()
    result = _write(middleware, runtime, files, "/w/index.html", '<script src="gone.js"></script>')
    assert "refers to files" not in result.content


def test_missing_references_fail_the_run_and_every_defect_is_listed(files) -> None:
    middleware, runtime = WriteCheckMiddleware(), _runtime()
    _write(middleware, runtime, files, "/w/index.html", '<script src="gone.js"></script>')
    _write(middleware, runtime, files, "/w/a.py", "def (")
    payload = build_run_verification(status="success", stop_reason="step_budget_capped", evidence=_evidence(runtime))
    assert payload["verdict"] == "failed"
    assert payload["reasons"] == ["syntax_errors", "missing_references", "stopped_early"]


# -- API contract -------------------------------------------------------------------

_ROUTES = "from fastapi import FastAPI\napp = FastAPI()\n@app.patch('/lo/{ma}')\ndef sua(ma): ...\n"
_BACKEND = "/mnt/user-data/workspace/erp/backend/main.py"
_FRONTEND = "/mnt/user-data/workspace/erp/js/lo.js"


@pytest.fixture
def searchable(files, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Let the route lookup search the in-memory files the way the sandbox searches a folder."""

    def find(_runtime, root: str, _pattern: str, *, glob: str):
        return [path for path in files if path.startswith(f"{root}/") and path.endswith(".py")], False

    monkeypatch.setattr("vassilflow.sandbox.project_routes.find_files_containing", find)
    files[_BACKEND] = _ROUTES
    return files


def test_api_mismatches_are_reported_with_the_routes_that_exist(searchable) -> None:
    middleware, runtime = WriteCheckMiddleware(WriteCheckConfig(api_contract=True)), _runtime()
    result = _write(middleware, runtime, searchable, _FRONTEND, "api.patch(`/lo/${ma}/trang-thai`, {});\n")
    assert "line 1 PATCH /lo/{}/trang-thai: no such path" in result.content
    assert "Routes the backend declares there: PATCH /lo/{}." in result.content
    payload = build_run_verification(status="success", stop_reason=None, evidence=_evidence(runtime))
    assert (payload["verdict"], payload["reasons"]) == ("failed", ["api_mismatch"])
    assert payload["api_mismatches"] == [{"path": _FRONTEND, "call": "line 1 PATCH /lo/{}/trang-thai: no such path"}]
    assert "API calls without a backend route" in blocking_verification_summary(payload, ["failed"])

    result = _write(middleware, runtime, searchable, _FRONTEND, "api.patch(`/lo/${ma}`, {});\n")
    assert "API routes" not in result.content
    assert build_run_verification(status="success", stop_reason=None, evidence=_evidence(runtime))["api_mismatches_count"] == 0


@pytest.mark.parametrize("tool", ["write_file", "bash"])
def test_an_open_mismatch_clears_when_the_backend_gains_the_route(searchable, tool: str) -> None:
    middleware, runtime = WriteCheckMiddleware(WriteCheckConfig(api_contract=True)), _runtime()
    _write(middleware, runtime, searchable, _FRONTEND, "api.post('/lo/1')\n")
    assert _evidence(runtime)["api"] == {_FRONTEND: ["line 1 POST /lo/1: the path exists, but not with this method"]}
    fixed = _ROUTES + "@app.post('/lo/{ma}')\ndef tao(ma): ...\n"
    if tool == "write_file":
        _write(middleware, runtime, searchable, _BACKEND, fixed)
    else:
        searchable[_BACKEND] = fixed
        middleware.wrap_tool_call(_request("bash", {"command": "python patch.py"}, runtime), lambda _request: _ok())
    assert _evidence(runtime)["api"] == {}


def test_api_contract_is_opt_in_and_needs_a_backend_beside_the_file(searchable, monkeypatch: pytest.MonkeyPatch) -> None:
    broken = "api.patch('/lo/1/sai')\n"
    assert WriteCheckConfig().api_contract is False
    assert "API routes" not in _write(WriteCheckMiddleware(), _runtime(), searchable, _FRONTEND, broken).content
    middleware = WriteCheckMiddleware(WriteCheckConfig(api_contract=True))
    # The backend may sit beside the frontend folder, but never outside the thread's storage.
    assert "API routes" in _write(middleware, _runtime(), searchable, "/mnt/user-data/workspace/web/lo.js", broken).content
    assert "API routes" not in _write(middleware, _runtime(), searchable, "/srv/web/lo.js", broken).content

    def unavailable(*_args, **_kwargs):
        raise OSError("search failed")

    monkeypatch.setattr("vassilflow.sandbox.project_routes.find_files_containing", unavailable)
    assert "API routes" not in _write(middleware, _runtime(), searchable, _FRONTEND, broken).content


def _evidence_for(files, steps) -> dict:
    middleware, runtime = WriteCheckMiddleware(), _runtime()
    for step in steps:
        if step[0] == "write":
            _write(middleware, runtime, files, step[1], step[2])
        else:
            middleware.wrap_tool_call(_request("run_project_tests", {}, runtime), lambda _r, code=step[1]: _ok("...", exit_code=code))
    return runtime.context.get(RUN_EVIDENCE_CONTEXT_KEY)


@pytest.mark.parametrize(
    ("status", "stop_reason", "steps", "verdict", "reason"),
    [
        ("success", None, [("write", "/w/a.py", "x = 1"), ("test", 0)], "success", "tests_passed_after_last_write"),
        ("success", None, [("test", 0), ("write", "/w/a.py", "x = 1")], "unverified", "no_tests_after_last_write"),
        # pytest found no tests: nothing failed, and a failure before it still stands.
        ("success", None, [("write", "/w/a.js", "x = 1"), ("test", 5)], "unverified", "no_tests_after_last_write"),
        ("success", None, [("write", "/w/a.py", "x = 1"), ("test", 1), ("test", 5)], "failed", "tests_failed"),
        ("success", None, [("write", "/w/a.py", "x = 1")], "unverified", "no_tests_after_last_write"),
        ("success", None, [], "unverified", "no_checkable_output"),
        ("success", None, [("test", 0)], "success", "tests_passed"),
        ("success", None, [("write", "/w/a.py", "def (")], "failed", "syntax_errors"),
        ("success", None, [("write", "/w/a.py", "def ("), ("write", "/w/a.py", "x = 1"), ("test", 0)], "success", "tests_passed_after_last_write"),
        ("success", None, [("write", "/w/a.py", "x = 1"), ("test", 0), ("test", 1)], "failed", "tests_failed"),
        ("success", "step_budget_capped", [("write", "/w/a.py", "x = 1")], "partial", "stopped_early"),
        ("error", "recursion_capped", [("write", "/w/a.py", "x = 1")], "partial", "stopped_early"),
        ("error", "recursion_capped", [], "failed", "stopped_early"),
        ("error", None, [("write", "/w/a.py", "x = 1"), ("test", 0)], "failed", "run_error"),
        ("interrupted", None, [("write", "/w/a.py", "def (")], "interrupted", None),
        ("waiting_for_input", None, [], "waiting", None),
    ],
)
def test_verdict_follows_the_recorded_evidence(files, status, stop_reason, steps, verdict, reason) -> None:
    payload = build_run_verification(status=status, stop_reason=stop_reason, evidence=_evidence_for(files, steps))
    assert payload["verdict"] == verdict
    assert payload["reasons"] == ([reason] if reason else [])


def test_verdict_lists_failing_files(files) -> None:
    evidence = _evidence_for(files, [("write", "/w/a.py", "def ("), ("write", "/w/b.json", "{"), ("write", "/w/c.py", "x = 1")])
    payload = build_run_verification(status="success", stop_reason=None, evidence=evidence)
    assert payload["files_written"] == 3 and payload["files_checked"] == 3 and payload["files_failing_count"] == 2
    assert {item["path"] for item in payload["files_failing"]} == {"/w/a.py", "/w/b.json"}


def test_only_configured_verdicts_block_dependent_work(files) -> None:
    middleware, runtime = WriteCheckMiddleware(), _runtime()
    _write(middleware, runtime, files, "/w/index.html", '<script src="gone.js"></script>')
    _write(middleware, runtime, files, "/w/a.py", "def (")
    failed = build_run_verification(status="success", stop_reason=None, evidence=_evidence(runtime))
    summary = blocking_verification_summary(failed, ["failed"])
    assert summary.startswith("Run verification: failed (syntax_errors, missing_references)")
    assert "/w/a.py" in summary and "/w/gone.js" in summary
    unverified = build_run_verification(status="success", stop_reason=None, evidence=None)
    assert blocking_verification_summary(unverified, ["failed"]) is None
    assert blocking_verification_summary(unverified, ["failed", "unverified"]).startswith("Run verification: unverified")
    assert blocking_verification_summary(None, ["failed"]) is None


def test_budget_stops_are_recognised() -> None:
    assert is_budget_stop("recursion_capped") and is_budget_stop("step_budget_capped")
    assert not is_budget_stop("user_cancelled") and not is_budget_stop(None)


def test_missing_evidence_never_claims_success() -> None:
    assert verification_without_evidence("running", None)["verdict"] is None
    unrecorded = verification_without_evidence("success", None)
    assert unrecorded["verdict"] == "unverified" and unrecorded["reasons"] == ["no_evidence_recorded"] and unrecorded["recorded"] is False
    assert verification_without_evidence("interrupted", None)["verdict"] == "interrupted"


# -- API ----------------------------------------------------------------------------


def _verification_client(*, status: str, content: dict | None, run_thread_id: str = "thread-v"):
    from uuid import UUID

    from _router_auth_helpers import make_authed_test_app
    from fastapi.testclient import TestClient

    from app.gateway.auth.models import User
    from app.gateway.routers import thread_runs
    from vassilflow.runtime.events.store.memory import MemoryRunEventStore
    from vassilflow.runtime.runs.manager import RunManager
    from vassilflow.runtime.runs.store.memory import MemoryRunStore

    run_store, event_store = MemoryRunStore(), MemoryRunEventStore()
    asyncio.run(run_store.put("run-v", thread_id=run_thread_id, user_id=None, status=status))
    if content is not None:
        asyncio.run(event_store.put(thread_id="thread-v", run_id="run-v", event_type="run.verification", category="outputs", content=content))
    app = make_authed_test_app(user_factory=lambda: User(id=UUID("00000000-0000-0000-0000-000000000321"), email="v@example.com", password_hash="x", system_role="user"))
    app.state.run_store = run_store
    app.state.run_event_store = event_store
    app.state.run_manager = RunManager(store=run_store)
    app.include_router(thread_runs.router)
    return TestClient(app)


_URL = "/api/threads/thread-v/runs/run-v/verification"


def test_api_returns_the_recorded_verdict(files) -> None:
    content = build_run_verification(status="success", stop_reason=None, evidence=_evidence_for(files, [("write", "/w/a.py", "def (")]))
    with _verification_client(status="success", content=content) as client:
        body = client.get(_URL).json()
    assert body["recorded"] is True and body["verdict"] == "failed" and body["files_failing_count"] == 1
    assert body["run_id"] == "run-v"


@pytest.mark.parametrize(("status", "verdict", "reasons"), [("success", "unverified", ["no_evidence_recorded"]), ("running", None, ["run_active"])])
def test_api_never_claims_success_without_a_verdict(status: str, verdict: str | None, reasons: list[str]) -> None:
    with _verification_client(status=status, content=None) as client:
        body = client.get(_URL).json()
    assert body["recorded"] is False and body["verdict"] == verdict and body["reasons"] == reasons


def test_api_hides_a_run_of_another_thread() -> None:
    with _verification_client(status="success", content=None, run_thread_id="other") as client:
        assert client.get(_URL).status_code == 404
