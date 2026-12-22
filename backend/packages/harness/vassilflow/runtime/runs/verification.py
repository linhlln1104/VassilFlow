"""Run-level verification verdict built from recorded evidence.

``RunStatus`` says how the run *ended* (success, error, interrupted, waiting).
It cannot say whether the work it produced was checked. A run that wrote eight
files and stopped at its step budget ends ``success`` with a stop reason, and a
run whose files do not parse can end ``success`` too. The verdict answers the
other question, from evidence the harness recorded itself, never from the
model's own report:

- ``success``: files changed and a test run after the last write passed, or no
  file changed and a test run passed.
- ``failed``: a written file failed its syntax check, a written page or module
  refers to a local file that does not exist, a written frontend file calls an
  API route the backend does not declare, the last test run failed, or the run
  ended with an error that is not a budget stop.
- ``partial``: the run stopped at a budget or guard (``*_capped``) after it
  changed files.
- ``unverified``: the run changed files and nothing tested them after the last
  write, or it produced nothing the harness can check.
- ``waiting``: the run paused for input or approval; the verdict follows when
  it resumes and settles.
- ``interrupted``: the run was cancelled.

The evidence lives in ``runtime.context[RUN_EVIDENCE_CONTEXT_KEY]`` and is
written by ``WriteCheckMiddleware``. The worker persists the verdict as the
run-scoped ``run.verification`` event.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Literal

RUN_EVIDENCE_CONTEXT_KEY = "__run_evidence"
RUN_VERIFICATION_EVENT_TYPE = "run.verification"
RUN_VERIFICATION_EVENT_CATEGORY = "outputs"
RUN_VERIFICATION_SCHEMA_VERSION = 1

Verdict = Literal["success", "failed", "partial", "unverified", "waiting", "interrupted"]
VERDICTS: tuple[Verdict, ...] = ("success", "failed", "partial", "unverified", "waiting", "interrupted")

_MAX_LISTED_FILES = 20
_MAX_ERROR_CHARS = 300
_BUDGET_STOP_REASONS = frozenset({"model_stream_interrupted"})


def is_budget_stop(stop_reason: object) -> bool:
    """Return whether ``stop_reason`` is a budget or guard stop rather than a crash."""
    return isinstance(stop_reason, str) and (stop_reason.endswith("_capped") or stop_reason in _BUDGET_STOP_REASONS)


def new_evidence() -> dict[str, Any]:
    """Return an empty, JSON-safe evidence record."""
    return {"seq": 0, "writes": {}, "checks": {}, "tests": [], "refs": {}, "ref_status": {}, "api": {}}


def _int(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def build_run_verification(*, status: str, stop_reason: str | None, evidence: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return the JSON-safe verification payload for a terminal or paused run."""
    evidence = evidence if isinstance(evidence, Mapping) else {}
    writes = evidence.get("writes") if isinstance(evidence.get("writes"), Mapping) else {}
    checks = evidence.get("checks") if isinstance(evidence.get("checks"), Mapping) else {}
    tests = [t for t in evidence.get("tests") or [] if isinstance(t, Mapping)]

    last_write_seq = max((_int(w.get("seq")) for w in writes.values() if isinstance(w, Mapping)), default=0)
    failing: list[dict[str, str]] = []
    checked = 0
    for path, check in checks.items():
        if not isinstance(check, Mapping) or path not in writes:
            continue
        if check.get("ok") is True:
            checked += 1
        elif check.get("ok") is False:
            checked += 1
            failing.append({"path": str(path), "error": str(check.get("error") or "")[:_MAX_ERROR_CHARS]})
    refs = evidence.get("refs") if isinstance(evidence.get("refs"), Mapping) else {}
    ref_status = evidence.get("ref_status") if isinstance(evidence.get("ref_status"), Mapping) else {}
    missing_refs: list[dict[str, str]] = []
    for source, targets in refs.items():
        if source not in writes or not isinstance(targets, list):
            continue
        missing_refs.extend({"path": str(source), "missing": str(target)} for target in targets if ref_status.get(target) is False)
    api = evidence.get("api") if isinstance(evidence.get("api"), Mapping) else {}
    api_mismatches = [{"path": str(source), "call": str(call)[:_MAX_ERROR_CHARS]} for source, calls in api.items() if source in writes and isinstance(calls, list) for call in calls]
    relevant_tests = [t for t in tests if _int(t.get("seq")) > last_write_seq] if writes else tests
    last_test = relevant_tests[-1].get("outcome") if relevant_tests else None
    passed_tests = sum(1 for t in tests if t.get("outcome") == "passed")
    failed_tests = sum(1 for t in tests if t.get("outcome") == "failed")

    # Every defect that applies is listed; the first one decides the verdict.
    defects = [
        reason
        for reason, applies in (
            ("syntax_errors", bool(failing)),
            ("missing_references", bool(missing_refs)),
            ("api_mismatch", bool(api_mismatches)),
            ("tests_failed", last_test == "failed"),
            ("run_error", status in ("error", "timeout") and not is_budget_stop(stop_reason)),
            ("stopped_early", is_budget_stop(stop_reason)),
        )
        if applies
    ]
    reasons: list[str] = []
    verdict: Verdict
    if status == "interrupted":
        verdict = "interrupted"
    elif status == "waiting_for_input":
        verdict = "waiting"
    elif defects:
        reasons = defects
        verdict = "partial" if defects == ["stopped_early"] and writes else "failed"
    elif last_test == "passed":
        verdict = "success"
        reasons.append("tests_passed_after_last_write" if writes else "tests_passed")
    else:
        verdict = "unverified"
        reasons.append("no_tests_after_last_write" if writes else "no_checkable_output")

    return {
        "schema_version": RUN_VERIFICATION_SCHEMA_VERSION,
        "verdict": verdict,
        "reasons": reasons,
        "status": status,
        "stop_reason": stop_reason,
        "files_written": len(writes),
        "files_checked": checked,
        "files_failing": failing[:_MAX_LISTED_FILES],
        "files_failing_count": len(failing),
        "missing_references": missing_refs[:_MAX_LISTED_FILES],
        "missing_references_count": len(missing_refs),
        "api_mismatches": api_mismatches[:_MAX_LISTED_FILES],
        "api_mismatches_count": len(api_mismatches),
        "tests": {"passed": passed_tests, "failed": failed_tests, "after_last_write": last_test},
    }


def blocking_verification_summary(content: Mapping[str, Any] | None, block_on: Sequence[str]) -> str | None:
    """Return a short reason when a stored verdict blocks dependent work, else None."""
    if not isinstance(content, Mapping) or content.get("verdict") not in block_on:
        return None
    reasons = [str(reason) for reason in content.get("reasons") or [] if isinstance(reason, str)]
    parts = [f"Run verification: {content.get('verdict')} ({', '.join(reasons) or 'no reason recorded'})"]
    failing = [item.get("path") for item in content.get("files_failing") or [] if isinstance(item, Mapping)]
    if failing:
        parts.append("files that do not parse: " + ", ".join(str(path) for path in failing[:5]))
    missing = [item.get("missing") for item in content.get("missing_references") or [] if isinstance(item, Mapping)]
    if missing:
        parts.append("missing referenced files: " + ", ".join(str(path) for path in missing[:5]))
    calls = [f"{item.get('path')} {item.get('call')}" for item in content.get("api_mismatches") or [] if isinstance(item, Mapping)]
    if calls:
        parts.append("API calls without a backend route: " + ", ".join(calls[:5]))
    return "; ".join(parts)[:2000]


def verification_without_evidence(status: str, stop_reason: str | None) -> dict[str, Any]:
    """Describe a run that has no persisted verdict, such as an older or still-active run."""
    payload = build_run_verification(status=status, stop_reason=stop_reason, evidence=None)
    payload["recorded"] = False
    if status in ("pending", "running"):
        payload["verdict"] = None
        payload["reasons"] = ["run_active"]
    elif payload["verdict"] == "unverified":
        payload["reasons"] = ["no_evidence_recorded"]
    return payload
