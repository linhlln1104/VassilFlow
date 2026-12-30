"""What an experiment spent, model call by model call.

The host's event log is the source: one row per model call, under the call's own
id, so a call that is logged twice counts once. The total that the host keeps
per run is compared with it. Use that the log does not show, such as a
subagent's, is reported as ``unlisted``; use that nobody recorded is ``missing``
and is never counted as zero.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

TOKENS = ("input_tokens", "output_tokens", "total_tokens", "cache_read_tokens", "cache_write_tokens", "reasoning_tokens")
EXECUTOR = "executor"
# A session's role by the letters of its label.
_ROLES = {"base": EXECUTOR, "inv": "inv", "dom": "dom", "agg": "compose", "c": "compose", "fix": "compose", "select": "select", "experience": "reflect"}
SESSION_ROLES = ("inv", "dom", "compose", "select", "reflect")
ROLES = (EXECUTOR, *SESSION_ROLES)
# Spent after the result was ready.
AFTER_RESULT = frozenset({"reflect"})


def session_role(label: str) -> str:
    return _ROLES.get(label.rstrip("0123456789"), "compose")


def _count(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def call_row(metadata: Mapping[str, Any], *, tool_calls: int = 0) -> dict[str, Any]:
    """One logged model call. The token fields are None when the provider reported none."""
    usage = metadata.get("usage") if isinstance(metadata.get("usage"), Mapping) else {}
    known = bool(usage) and _count(usage.get("total_tokens")) + _count(usage.get("input_tokens")) + _count(usage.get("output_tokens")) > 0
    read, wrote = usage.get("input_token_details") or {}, usage.get("output_token_details") or {}
    tokens: dict[str, int | None] = dict.fromkeys(TOKENS)
    if known:
        spent, made = _count(usage.get("input_tokens")), _count(usage.get("output_tokens"))
        tokens = {
            "input_tokens": spent,
            "output_tokens": made,
            "total_tokens": _count(usage.get("total_tokens")) or spent + made,
            "cache_read_tokens": _count(read.get("cache_read")) if isinstance(read, Mapping) else 0,
            "cache_write_tokens": _count(read.get("cache_creation")) if isinstance(read, Mapping) else 0,
            "reasoning_tokens": _count(wrote.get("reasoning")) if isinstance(wrote, Mapping) else 0,
        }
    return {
        "call_id": metadata.get("langchain_run_id"),
        "caller": metadata.get("caller"),
        "model": metadata.get("model"),
        "provider": metadata.get("provider"),
        "status": metadata.get("status") or "ok",
        "stop_reason": metadata.get("stop_reason"),
        "error_type": metadata.get("error_type"),
        "latency_ms": metadata.get("latency_ms"),
        "tool_calls": tool_calls,
        **tokens,
    }


@dataclass
class RunCost:
    """One run of an experiment: a rollout, or one attempt of a session."""

    label: str
    role: str
    attempt: int = 1
    thread_id: str = ""
    run_id: str = ""
    status: str = ""
    seconds: float = 0.0
    requested_model: str | None = None
    requested_effort: str | None = None
    effective_model: str | None = None
    effective_effort: str | None = None
    # Models that answered, with their calls and tokens.
    models: dict[str, dict[str, int]] = field(default_factory=dict)
    calls: int = 0
    failed_calls: int = 0
    tool_calls: int = 0
    tokens: dict[str, int] | None = None
    # The host's total for the run, and the part of it that no logged call explains.
    recorded_total: int | None = None
    unlisted_tokens: int = 0
    # Calls whose provider reported no use.
    calls_without_usage: int = 0
    # Why the model or the effort is not the one asked for.
    fallback: str | None = None

    @property
    def total(self) -> int | None:
        """Every token of the run that anyone recorded; None when nobody did."""
        if self.tokens is None and self.recorded_total is None:
            return None
        return max((self.tokens or {}).get("total_tokens", 0), self.recorded_total or 0)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self) | {"total_tokens": self.total}


def add_calls(cost: RunCost, rows: Iterable[Mapping[str, Any]], *, recorded_total: int | None) -> list[dict[str, Any]]:
    """Count ``rows`` into ``cost`` and return them, each call once."""
    once: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(rows):
        key = str(row.get("call_id") or f"unnamed-{index}")
        # A provider may log a call again with its use filled in.
        if key not in once or (once[key]["total_tokens"] is None and row.get("total_tokens") is not None):
            once[key] = dict(row)
    kept = list(once.values())
    known = [row for row in kept if row["total_tokens"] is not None]
    cost.calls = len(kept)
    cost.failed_calls = sum(1 for row in kept if row["status"] != "ok")
    cost.tool_calls = sum(row["tool_calls"] for row in kept)
    cost.calls_without_usage = sum(1 for row in kept if row["total_tokens"] is None and row["status"] == "ok")
    cost.tokens = {name: sum(row[name] or 0 for row in known) for name in TOKENS} if known else None
    for row in kept:
        entry = cost.models.setdefault(str(row["model"] or "unknown"), {"calls": 0, "total_tokens": 0})
        entry["calls"] += 1
        entry["total_tokens"] += row["total_tokens"] or 0
    # The host writes 0 both for no use and for no record.
    cost.recorded_total = recorded_total or None
    cost.unlisted_tokens = max(0, (cost.recorded_total or 0) - (cost.tokens or {}).get("total_tokens", 0))
    return kept


def _sum(costs: Sequence[RunCost]) -> dict[str, Any]:
    totals = [cost.total for cost in costs]
    return {
        "runs": len(costs),
        "calls": sum(cost.calls for cost in costs),
        "failed_calls": sum(cost.failed_calls for cost in costs),
        "tool_calls": sum(cost.tool_calls for cost in costs),
        "seconds": round(sum(cost.seconds for cost in costs), 3),
        "total_tokens": sum(total or 0 for total in totals),
        **{name: sum((cost.tokens or {}).get(name, 0) for cost in costs) for name in TOKENS if name != "total_tokens"},
        "unlisted_tokens": sum(cost.unlisted_tokens for cost in costs),
        "runs_without_usage": sum(1 for total in totals if total is None),
        "calls_without_usage": sum(cost.calls_without_usage for cost in costs),
    }


def summary(costs: Sequence[RunCost]) -> dict[str, Any]:
    """The whole loop, the part until the result was ready, and each role."""
    before = [cost for cost in costs if cost.role not in AFTER_RESULT]
    return {
        "total": _sum(costs),
        "to_result": _sum(before),
        "roles": {role: _sum([cost for cost in costs if cost.role == role]) for role in ROLES if any(cost.role == role for cost in costs)},
        "runs": [cost.to_dict() for cost in costs],
        "fallbacks": [{"label": cost.label, "role": cost.role, "attempt": cost.attempt, "reason": cost.fallback} for cost in costs if cost.fallback],
        # False means the totals are a lower bound.
        "complete": all(cost.total is not None and not cost.calls_without_usage for cost in costs),
    }


@dataclass(frozen=True)
class Limits:
    """Caps that the operator or the owner set; None is no cap.

    A running call cannot be taken back, so a cap can be passed by the calls in
    flight when it is reached.
    """

    run_tokens: int | None = None
    run_calls: int | None = None
    experiment_tokens: int | None = None
    experiment_calls: int | None = None

    @property
    def any(self) -> bool:
        return any(value is not None for value in (self.run_tokens, self.run_calls, self.experiment_tokens, self.experiment_calls))

    def run_reached(self, tokens: int, calls: int) -> str | None:
        """The stop reason of a run that used this much."""
        if self.run_tokens is not None and tokens >= self.run_tokens:
            return "run_tokens_capped"
        return "run_calls_capped" if self.run_calls is not None and calls >= self.run_calls else None

    def experiment_reached(self, tokens: int, calls: int) -> str | None:
        if self.experiment_tokens is not None and tokens >= self.experiment_tokens:
            return "experiment_tokens_capped"
        return "experiment_calls_capped" if self.experiment_calls is not None and calls >= self.experiment_calls else None
