"""API contract comparison: routes from source, calls from scripts, and the acceptance leaf."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from vassilflow.sandbox.local.local_sandbox import LocalSandbox
from vassilflow.subagents.acceptance_checks import check_acceptance_criteria, criterion_reads_files
from vassilflow.utils.api_contract import api_calls, compare, describe_mismatch, fastapi_routes, openapi_routes

BACKEND = {
    "app/main.py": """
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from app.api.v1 import api_router
from app.config import settings

app = FastAPI()
app.include_router(api_router, prefix=settings.api_v1_prefix)
app.mount("/static", StaticFiles(directory="static"))

@app.get("/health")
def health(): ...
""",
    "app/api/v1/__init__.py": """
from fastapi import APIRouter
from app.api.v1 import (r_kiln, r_lo)
from .r_files import router as files_router

api_router = APIRouter()
api_router.include_router(r_kiln.router)
api_router.include_router(r_lo.router)
api_router.include_router(files_router, prefix="/files")
""",
    "app/api/v1/r_kiln.py": """
from fastapi import APIRouter
router = APIRouter(prefix="/kiln", tags=["kiln"])

@router.get("/lich", response_model=list)
def ds(): ...

@router.post("/lich")
async def tao(): ...

@router.api_route("/lich/{ma}", methods=["PUT", "DELETE"])
def sua(ma: str): ...
""",
    "app/api/v1/r_lo.py": """
from fastapi import APIRouter
router = APIRouter(prefix="/lo")

@router.get("")
def ds(): ...

@router.patch("/{ma_lo}")
def sua(ma_lo: str): ...
""",
    "app/api/v1/r_files.py": """
from fastapi import APIRouter
router = APIRouter()
router.add_api_route("/{path:path}", lambda path: path, methods=["GET"])
""",
}


def _results(script: str, sources: dict[str, str] | None = None, name: str = "app.js") -> list[tuple]:
    table = fastapi_routes(sources or BACKEND)
    return [(f.call.method, f.call.path, f.result) for f in compare(api_calls(name, script), table)]


# -- routes -------------------------------------------------------------------------


def test_routes_follow_routers_across_files_and_a_prefix_from_settings() -> None:
    table = fastapi_routes(BACKEND)
    assert table.complete is True
    assert {(r.method, "/".join(r.segments)) for r in table.routes} == {
        ("GET", "health"),
        ("GET", "kiln/lich"),
        ("POST", "kiln/lich"),
        ("PUT", "kiln/lich/{}"),
        ("DELETE", "kiln/lich/{}"),
        ("GET", "lo"),
        ("PATCH", "lo/{}"),
        ("GET", "files/{*}"),
    }
    assert table.under("/api/v1/lo/x") == ["GET /lo", "PATCH /lo/{}"]


def test_sources_without_fastapi_have_no_table() -> None:
    assert fastapi_routes({}) is None
    assert fastapi_routes({"a.py": "import flask\napp = flask.Flask(__name__)\n"}) is None


@pytest.mark.parametrize(
    "extra",
    [
        "for r in routers:\n    app.include_router(r)\n",
        "app.include_router(auth.get_auth_router(backend), prefix='/kiln')\n",
        "app.mount('/kiln', other_app)\n",
        "app.add_route('/kiln/x', handler)\n",
        "PATH = '/kiln/x'\n@app.get(PATH)\ndef f(): ...\n",
        "from core import application\n@application.get('/kiln/x')\ndef f(): ...\n",
        "def broken(:\n",
    ],
)
def test_a_route_registered_at_run_time_stops_every_mismatch(extra: str) -> None:
    sources = {**BACKEND, "app/extra.py": "from fastapi import FastAPI\napp = FastAPI()\n" + extra}
    assert fastapi_routes(sources).complete is False
    assert _results("api.get('/kiln/x')", sources) == [("GET", "/kiln/x", "unresolved")]
    assert _results("api.get('/kiln/lich')", sources) == [("GET", "/kiln/lich", "ok")]


def test_a_router_nobody_includes_excuses_a_call_but_a_catch_all_page_proves_nothing() -> None:
    unused = {**BACKEND, "app/api/v1/r_new.py": "from fastapi import APIRouter\nrouter = APIRouter(prefix='/kiln')\n@router.get('/moi')\ndef f(): ...\n"}
    assert _results("api.get('/kiln/moi')", unused) == [("GET", "/kiln/moi", "ok")]
    spa = {**BACKEND, "app/main.py": BACKEND["app/main.py"] + "\n@app.get('/{full_path:path}')\ndef page(full_path): ...\n"}
    assert _results("api.get('/kiln/sai'); api.post('/kiln/sai')", spa) == [("GET", "/kiln/sai", "unresolved"), ("POST", "/kiln/sai", "unknown_path")]


def test_openapi_documents() -> None:
    document = {"openapi": "3.1.0", "paths": {"/api/v1/lo/{ma_lo}": {"parameters": [], "patch": {}}, "/health": {"get": {}}}}
    table = openapi_routes(document)
    assert [(r.method, r.segments) for r in table.routes] == [("PATCH", ("lo", "{}")), ("GET", ("health",))]
    for other in ({}, [], {"openapi": "3.1.0"}, {"openapi": "3.1.0", "paths": {}}, {"paths": {"/a": {"get": {}}}}):
        assert openapi_routes(other) is None


# -- calls --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("script", "expected"),
    [
        ("Api.get('/lo?limit=5')", ("GET", "/lo")),
        ("API.patch('/lo/' + encodeURIComponent(ma), {a: 1})", ("PATCH", "/lo/{}")),
        ("await api.del(`/kiln/lich/${encodeURIComponent(x.ma || `a${b}`)}`)", ("DELETE", "/kiln/lich/{}")),
        ("fetch(`${BASE}/lo/${ma}`, { method: 'PATCH', body })", ("PATCH", "/lo/{}")),
        ("fetch(API_BASE + '/lo')", ("GET", "/lo")),
        ("fetch('http://localhost:8000/api/v1/lo')", ("GET", "/api/v1/lo")),
        ("fetch('/lo', options)", (None, "/lo")),
        ("fetch('/lo', { method: isNew ? 'POST' : 'PUT' })", (None, "/lo")),
        ("fetch('/lo', { ...options })", (None, "/lo")),
        ("request('POST', '/lo', body)", ("POST", "/lo")),
        ("axios({ url: '/lo', method: 'post' })", ("POST", "/lo")),
        ("http.get<Lo[]>('/lo')", ("GET", "/lo")),
        ("goiApi('/lo')", (None, "/lo")),
        ("window.LG?.api.post('/kiln/lich', { method: 'DELETE' })", ("POST", "/kiln/lich")),
    ],
)
def test_calls_are_read_with_their_method(script: str, expected: tuple) -> None:
    assert [(c.method, c.path) for c in api_calls("a.ts", script)] == [expected]


@pytest.mark.parametrize(
    "script",
    [
        "// api.get('/kiln/x')\n/* API.get('/kiln/x') */",
        "const huong_dan = \"api.get('/kiln/x')\";",
        "duong.split('/kiln/x'); router.push('/kiln/x'); location.assign('/kiln/x')",
        "cache.delete('/kiln/lich'); new Map().get(k); sessionStorage.getItem('/kiln/x')",
        "fetch('https://example.com/kiln/x'); fetch(url); fetch(ok ? '/kiln/x' : '/lo'); api.get('//cdn/x')",
        "const app = express(); app.get('/kiln/x', handler)",
        "const r = /api.get('\\/kiln/x')/;",
    ],
)
def test_text_that_is_no_request_is_not_read_as_one(script: str) -> None:
    assert api_calls("a.js", script) == []


def test_calls_in_a_page_keep_their_line_and_other_files_are_ignored() -> None:
    page = "<p>api.get('/kiln/x')</p>\n<script>\n  let a = 1;\n  fetch('/lo');\n</script>\n"
    assert [(c.path, c.line) for c in api_calls("index.html", page)] == [("/lo", 4)]
    assert api_calls("a.py", "client.get('/kiln/x')") == []


def test_deeply_nested_callbacks_are_read_in_bounded_time() -> None:
    script = "f(function(){" * 3000 + "api.get('/lo')" + "})" * 3000
    assert [c.path for c in api_calls("a.js", script)] == ["/lo"]
    assert api_calls("a.js", "f(`${" * 5000) == []


# -- comparison ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("script", "result"),
    [
        ("api.get('/kiln/lich')", "ok"),
        ("api.get('/api/v1/kiln/lich/')", "ok"),
        ("api.get(`/kiln/lich${query}`)", "ok"),
        ("api.get('/files/a/b/c.pdf')", "ok"),
        ("api.put(`/kiln/${duong}`)", "ok"),
        ("api.patch('/lo/' + ma + '/trang-thai')", "unknown_path"),
        ("api.get('/kiln/lichh')", "unknown_path"),
        ("api.delete('/lo/' + ma)", "wrong_method"),
        ("api.post('/health')", "wrong_method"),
        ("api.get('/thoi-tiet/hom-nay')", "unresolved"),
        ("moTrang('/kiln/xem')", "unresolved"),
        ("tai('/kiln/lich'); tai('/kiln/sai')", "unknown_path"),
    ],
)
def test_only_certain_mismatches_are_reported(script: str, result: str) -> None:
    assert _results(script)[-1][2] == result


def test_a_mismatch_is_described_with_its_place() -> None:
    finding = compare(api_calls("lo.js", "\napi.patch(`/lo/${ma}/trang-thai`)"), fastapi_routes(BACKEND))[0]
    assert describe_mismatch(finding, "lo.js") == "lo.js:2 PATCH /lo/{}/trang-thai: no such path"
    finding = compare(api_calls("lo.js", "api.delete('/lo/1')"), fastapi_routes(BACKEND))[0]
    assert describe_mismatch(finding) == "line 1 DELETE /lo/1: the path exists, but not with this method"


# -- acceptance leaf ----------------------------------------------------------------


@pytest.fixture
def project(tmp_path, monkeypatch: pytest.MonkeyPatch):
    """A thread workspace on a real local sandbox, with paths resolved as in a run."""
    workspace = tmp_path / "workspace"
    for name, source in BACKEND.items():
        target = workspace / "erp" / "backend" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source, encoding="utf-8")
    (workspace / "erp" / "js").mkdir()
    thread_data = {"workspace_path": str(workspace), "uploads_path": str(tmp_path / "uploads"), "outputs_path": str(tmp_path / "outputs")}
    runtime = SimpleNamespace(state={"sandbox": {"sandbox_id": "local"}, "thread_data": thread_data}, context={"thread_id": "t"}, config={})
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_sandbox_initialized", lambda _runtime: LocalSandbox("local"))
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_thread_directories_exist", lambda _runtime: None)

    def check(criterion: str) -> tuple[bool, bool, str]:
        leaf = check_acceptance_criteria([criterion], runtime=runtime, thread_data=thread_data, admission_denied=False)["leaves"][0]
        assert leaf["family"] == "api_contract"
        return leaf["checked"], leaf["holds"], leaf["detail"]

    return SimpleNamespace(root=workspace / "erp", check=check, runtime=runtime, thread_data=thread_data)


def test_leaf_compares_files_with_the_backend_folder(project) -> None:
    (project.root / "js" / "lo.js").write_text("api.get('/lo'); goiApi('/lo');\n", encoding="utf-8")
    (project.root / "js" / "nung.js").write_text("api.get('/kiln/lich');\n", encoding="utf-8")
    files = json.dumps(["erp/js/lo.js", "/mnt/user-data/workspace/erp/js/nung.js"])
    checked, holds, detail = project.check(f"api_contract:erp/backend {files}")
    assert (checked, holds) == (True, True)
    assert detail == "3 calls match the backend's routes; HTTP method not visible in 1; payloads not compared"

    (project.root / "js" / "lo.js").write_text("api.patch('/lo/1/trang-thai');\napi.delete('/lo/1')", encoding="utf-8")
    checked, holds, detail = project.check(f"api_contract:erp/backend {files}")
    assert (checked, holds) == (True, False)
    assert detail == "lo.js:1 PATCH /lo/1/trang-thai: no such path (+1 more)"


def test_leaf_reads_every_script_and_page_of_a_folder(project) -> None:
    (project.root / "js" / "views").mkdir()
    (project.root / "js" / "views" / "lo.js").write_text("api.get('/lo')", encoding="utf-8")
    (project.root / "js" / "index.html").write_text("<script>api.get('/kiln/lich')</script>", encoding="utf-8")
    (project.root / "js" / "notes.md").write_text("api.get('/kiln/sai')", encoding="utf-8")
    assert project.check('api_contract:erp/backend ["erp/js"]')[2].startswith("2 calls match")
    (project.root / "js" / "views" / "nung.js").write_text("api.get('/kiln/sai')", encoding="utf-8")
    assert project.check('api_contract:erp/backend ["erp/js", "erp/js/index.html"]') == (True, False, "nung.js:1 GET /kiln/sai: no such path")


def test_leaf_accepts_an_openapi_file(project) -> None:
    (project.root / "openapi.json").write_text(json.dumps({"openapi": "3.0.0", "paths": {"/lo": {"get": {}}}}), encoding="utf-8")
    (project.root / "js" / "lo.js").write_text("api.get('/lo')", encoding="utf-8")
    assert project.check('api_contract:erp/openapi.json ["erp/js/lo.js"]')[:2] == (True, True)
    (project.root / "openapi.json").write_text("{}", encoding="utf-8")
    assert project.check('api_contract:erp/openapi.json ["erp/js/lo.js"]')[:2] == (False, False)


@pytest.mark.parametrize(
    ("script", "criterion", "checked", "detail"),
    [
        ("let a = 1;", 'api_contract:erp/backend ["erp/js/a.js"]', False, "no API calls found"),
        ("api.get('/thoi-tiet/x')", 'api_contract:erp/backend ["erp/js/a.js"]', False, "1 of 1 calls cannot be matched"),
        ("api.get('/lo')", 'api_contract:erp/js ["erp/js/a.js"]', False, "no FastAPI routes found"),
        ("api.get('/lo')", 'api_contract:../../elsewhere ["erp/js/a.js"]', False, "outside the shared thread workspace"),
        ("api.get('/lo')", 'api_contract:erp/backend ["erp/js/none.js"]', True, "file does not exist: erp/js/none.js"),
        ("api.get('/lo')", 'api_contract:erp/backend ["erp/backend/app"]', False, "no frontend scripts or pages in erp/backend/app"),
        ("api.get('/lo')", 'api_contract:erp/backend ["erp/none"]', False, "could not be searched"),
        ("api.get('/lo')", 'api_contract:erp/backend ["../elsewhere"]', False, "outside the shared thread workspace"),
        ("api.get('/lo')", 'api_contract:erp/backend ["erp/js/a.js', False, "name their folder when the list is long"),
        ("api.get('/lo')", "api_contract:erp/backend []", False, "requires a JSON array"),
        ("api.get('/lo')", "api_contract:erp/backend [1]", False, "requires a JSON array"),
        pytest.param("/*" + "x" * 1_000_001 + "*/", 'api_contract:erp/backend ["erp/js/a.js"]', False, "read cap", id="oversize"),
    ],
)
def test_leaf_never_holds_without_a_complete_comparison(project, script: str, criterion: str, checked: bool, detail: str) -> None:
    (project.root / "js" / "a.js").write_text(script, encoding="utf-8")
    result = project.check(criterion)
    assert result[:2] == (checked, False)
    assert detail in result[2]


def test_leaf_reads_nothing_without_sandbox_access(project) -> None:
    criterion = 'api_contract:erp/backend ["erp/js/a.js"]'
    assert criterion_reads_files(criterion) is True
    assert criterion_reads_files("http:GET http://localhost/ 200") is False

    def refuse(*_args):
        raise AssertionError("read without admission")

    leaf = check_acceptance_criteria([criterion], runtime=project.runtime, thread_data=project.thread_data, admission_denied=True, content_reader=refuse, size_prober=refuse)["leaves"][0]
    assert (leaf["checked"], leaf["holds"], leaf["detail"]) == (False, False, "sandbox access denied; files unverified")
