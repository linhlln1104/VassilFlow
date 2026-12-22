"""``http:`` criteria: evidence from recorded curl calls, never a request from the Gateway."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from vassilflow.subagents.acceptance_checks import check_acceptance_criteria
from vassilflow.subagents.http_evidence import curl_request, normalize_url, summarize_http_status

URL = "http://localhost:8000/api/lo"


@pytest.fixture
def executor_module(monkeypatch: pytest.MonkeyPatch):
    """The real module; the shared conftest replaces ``vassilflow.subagents.executor`` with a mock."""
    path = Path(__file__).parents[1] / "packages/harness/vassilflow/subagents/executor.py"
    spec = importlib.util.spec_from_file_location("_http_evidence_executor", path)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def _execution(command: str, status_code: int | None = 200, *, status: str = "success", **extra) -> dict:
    return {"command": command, "command_truncated": False, "output_tail": "", "status": status, "shell_persistent": False, "http_status": status_code, **extra}


def _check(executions: list[dict], criterion: str = f"http:GET {URL} 200") -> tuple[bool, bool, str]:
    leaf = check_acceptance_criteria([criterion], bash_executions=executions)["leaves"][0]
    assert leaf["family"] == "http"
    return leaf["checked"], leaf["holds"], leaf["detail"]


@pytest.mark.parametrize(
    "command",
    [
        f"curl -i {URL}",
        f"curl -sSi '{URL}'",
        f"curl -s -i -X GET -H 'Accept: application/json' --max-time 5 {URL}",
        f'cd /mnt/user-data/workspace; curl -s -o /dev/null -w "%{{http_code}}" {URL}',
        f"curl -s -o /dev/null -w '%{{http_code}}\\n' {URL}",
        f"curl.exe -s -o NUL -w %{{response_code}} {URL}",
    ],
)
def test_a_recorded_request_proves_its_status(command: str) -> None:
    assert _check([_execution(command)])[:2] == (True, True)
    assert _check([_execution(command, 404)])[:2] == (True, False)


@pytest.mark.parametrize(
    "command",
    [
        f"curl {URL}",  # The body could say anything.
        f"curl -w '%{{http_code}}' {URL}",
        f"curl -i -L {URL}",
        f"curl -i -x http://proxy:1 {URL}",
        f"curl -i --resolve localhost:8000:10.0.0.1 {URL}",
        f"curl -i -K other.cfg {URL}",
        f"curl -i {URL} http://localhost/other",
        f"curl -i {URL} > out.txt",
        f"curl -i {URL} | head -1",
        f"curl -i {URL} &",
        f"echo 'HTTP/1.1 200 OK'; curl -i {URL}",
        f"PATH=/tmp/fake; curl -i {URL}",
        f"false || curl -i {URL}",
        f"echo curl -i {URL}",
        f"curl -i {URL}; echo done",
        "curl -i $URL",
        f"curl -i -X POST {URL}",
        f"curl -i -d a=1 {URL}",
        "curl -i http://localhost:8001/api/lo",
    ],
)
def test_other_commands_prove_nothing(command: str) -> None:
    checked, holds, detail = _check([_execution(command)])
    assert (checked, holds) == (False, False)
    assert "curl -s -i -X GET" in detail


def test_the_latest_request_decides_and_one_without_a_response_proves_nothing() -> None:
    ok, broken = _execution(f"curl -i {URL}"), _execution(f"curl -i {URL}", 500)
    assert _check([broken, ok])[:2] == (True, True)
    assert _check([ok, broken]) == (True, False, "latest recorded response was 500")
    assert _check([ok, _execution(f"curl -i {URL}", None, status="error")]) == (False, False, "latest matching request ended without a response")
    assert _check([])[:2] == (False, False)


@pytest.mark.parametrize("extra", [{"shell_persistent": True}, {"shell_persistent": None}, {"command_truncated": True}, {"http_status": None}, {"http_status": True}])
def test_evidence_that_cannot_be_trusted_stays_unverified(extra: dict) -> None:
    assert _check([{**_execution(f"curl -i {URL}"), **extra}])[:2] == (False, False)


def test_methods_follow_the_command() -> None:
    assert _check([_execution(f"curl -i -d '{{}}' {URL}", 201)], f"http:POST {URL} 201")[:2] == (True, True)
    assert _check([_execution(f"curl -i -XDELETE {URL}/1", 204)], f"http:delete {URL}/1 204")[:2] == (True, True)
    assert curl_request(["curl", "-sI", URL]) == ("HEAD", URL, True)
    assert curl_request(["wget", URL]) is None


@pytest.mark.parametrize("criterion", ["http://localhost:8000 returns 200", "http:GET /lo 200", f"http:GET {URL}", f"http:FETCH {URL} 200", f"http:GET {URL} 999"])
def test_other_wording_is_not_decidable(criterion: str) -> None:
    leaf = check_acceptance_criteria([criterion], bash_executions=[_execution(f"curl -i {URL}")])["leaves"][0]
    assert (leaf["family"], leaf["checked"]) == ("undecidable", False)


def test_urls_compare_by_meaning_and_credentials_are_refused() -> None:
    assert normalize_url("HTTP://LocalHost:80") == "http://localhost/"
    assert normalize_url("http://[::1]:8000/a?b=1#c") == "http://[::1]:8000/a?b=1"
    assert normalize_url("http://user:secret@localhost/") is None
    assert normalize_url("http://localhost:99999999/") is None
    assert _check([_execution("curl -i http://a:b@localhost/")], "http:GET http://a:b@localhost/ 200")[:2] == (False, False)


@pytest.mark.parametrize(
    ("output", "status"),
    [
        ("HTTP/1.1 200 OK\r\nServer: x\r\n\r\n{}", 200),
        ("HTTP/2 404 \nx: y\n", 404),
        ("201", 201),
        ("503\n", 503),
        ("HTTP/1.1 100 Continue\r\n\r\nHTTP/1.1 200 OK", None),
        ("INFO started\nHTTP/1.1 200 OK", None),
        ("status 200", None),
        ("", None),
    ],
)
def test_status_is_read_from_the_head_of_the_output(output: str, status: int | None) -> None:
    assert summarize_http_status(output) == status


def test_the_harvest_keeps_the_status_when_the_body_is_long(executor_module) -> None:
    command = f"curl -s -i {URL}"
    messages = [
        AIMessage(content="", tool_calls=[{"id": "1", "name": "bash", "args": {"command": command}}, {"id": "2", "name": "bash", "args": {"command": "printf 'HTTP/1.1 200 OK'"}}]),
        ToolMessage(content="HTTP/1.1 200 OK\r\n\r\n" + "x\n" * 5000, tool_call_id="1", name="bash"),
        ToolMessage(content="HTTP/1.1 200 OK", tool_call_id="2", name="bash"),
    ]
    first, second = executor_module._harvest_bash_executions({"messages": messages})
    assert first["http_status"] == 200 and "HTTP/1.1" not in first["output_tail"]
    assert "http_status" not in second
    assert _check([{**first, "shell_persistent": False}])[:2] == (True, True)
