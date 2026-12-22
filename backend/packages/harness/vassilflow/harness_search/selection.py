# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# Modified for VassilFlow from harness2/core/selection.py: the anonymous ids
# and reply parsers are kept; the pool always contains the base rollout, the
# host's own verification ranks the pool before any model is asked, and an
# adapted harness must confirm its result on fresh paired rollouts.

"""Choose one harness: host evidence first, then fresh rollouts or a blind model choice."""

from __future__ import annotations

import hashlib
import random
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

_CHOICE = re.compile(r"```choice\s*\n?\s*([A-Za-z0-9_-]+)\s*\n?\s*```", re.S)
_WHY = re.compile(r"<why>(.*?)</why>", re.S)
_EXP = re.compile(r"<experience>(.*?)</experience>", re.S)
_EDITS = re.compile(r"<edits>(.*?)</edits>", re.S)
_NOTES = re.compile(r"<notes>(.*?)</notes>", re.S)

# The least a confirmed harness must save when its results are not better. Two
# samples of the same harness often differ by more than this, so the saving is
# taken over all confirmation pairs together.
MIN_SAVING = 0.10

_VERDICT_RANK = {"success": 5, "unverified": 4, "partial": 3, "waiting": 2, "failed": 1, "interrupted": 0}


@dataclass
class RunView:
    """What the method knows about one finished rollout. Never carries a model's grade."""

    label: str
    thread_id: str = ""
    run_id: str = ""
    status: str = "error"
    stop_reason: str | None = None
    verification: dict[str, Any] | None = None
    changed: list[str] = field(default_factory=list)
    final_text: str = ""
    error: str = ""
    seconds: float = 0.0
    # Every model token of the run; 0 when the host has no usage for it.
    tokens: int = 0

    @property
    def delivered(self) -> bool:
        return bool(self.changed)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> RunView:
        known = {key: data[key] for key in cls.__dataclass_fields__ if key in data}
        return cls(**known)


def _count(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def objective_key(view: RunView) -> tuple[int, int, int, int, int]:
    """Higher is better: delivered, ended cleanly, verdict, then fewer failed checks, missing refs and undeclared API routes."""
    verification = view.verification or {}
    verdict = str(verification.get("verdict") or "")
    failing = _count(verification.get("files_failing_count"))
    missing = _count(verification.get("missing_references_count")) + _count(verification.get("api_mismatches_count"))
    return (
        1 if view.delivered else 0,
        1 if view.status == "success" else 0,
        _VERDICT_RANK.get(verdict, 0) if view.delivered else 0,
        -failing,
        -missing,
    )


def top_tier(views: Sequence[RunView]) -> list[RunView]:
    """The rollouts no other rollout beats on host evidence."""
    if not views:
        return []
    best = max(objective_key(view) for view in views)
    return [view for view in views if objective_key(view) == best]


def nominate(views: Sequence[RunView]) -> str:
    """The cheapest of the best-verified adapted rollouts; the last one on a tie or without usage."""
    return min(reversed(list(views)), key=lambda view: view.tokens or float("inf")).label


def confirm(pairs: Sequence[tuple[str, RunView, RunView]]) -> dict[str, Any]:
    """Judge ``(task, base run, adapted run)`` triples made after the nomination.

    The adapted harness is confirmed when no adapted run has worse host evidence
    than the worst base run of the same task, and it either beats the base run
    in every pair or costs at least ``MIN_SAVING`` fewer tokens over all pairs.
    """
    base_tokens, tokens = sum(b.tokens for _, b, _ in pairs), sum(a.tokens for _, _, a in pairs)
    known = all(b.tokens and a.tokens for _, b, a in pairs)
    saving = round(1 - tokens / base_tokens, 4) if known and base_tokens else None
    floor: dict[str, tuple[int, ...]] = {}
    for task, base, _ in pairs:
        floor[task] = min(floor.get(task, objective_key(base)), objective_key(base))
    worse = [adapted.label for task, _, adapted in pairs if objective_key(adapted) < floor[task]]
    better = bool(pairs) and all(objective_key(adapted) > objective_key(base) for _, base, adapted in pairs)
    if worse:
        confirmed, why = False, f"Its host evidence was worse than the base harness in {len(worse)} of {len(pairs)} fresh rollouts."
    elif better:
        confirmed, why = True, "Its host evidence was better than the base harness in every fresh pair."
    elif saving is None:
        confirmed, why = False, "Its results were not better, and the host has no token usage to compare the cost."
    elif saving >= MIN_SAVING:
        confirmed, why = True, f"Its results were no worse and it used {saving:.0%} fewer tokens over {len(pairs)} fresh pairs."
    else:
        confirmed, why = False, f"Its results were not better and its token saving was {saving:.0%} over {len(pairs)} fresh pairs; at least {MIN_SAVING:.0%} is needed."
    return {"confirmed": confirmed, "why": why, "pairs": len(pairs), "base_tokens": base_tokens, "adapted_tokens": tokens, "saving": saving, "worse": worse}


def assign_ids(labels: Sequence[str], *, seed_text: str) -> dict[str, str]:
    """anon id -> label, by canonical sort then a seeded shuffle: stable across reruns."""
    seed = int(hashlib.sha1(seed_text.encode()).hexdigest()[:12], 16)
    ordered = sorted(labels)
    random.Random(seed).shuffle(ordered)
    return {_anon_id(i): label for i, label in enumerate(ordered)}


def _anon_id(index: int) -> str:
    """A..Z, AA..AZ, BA... -- always accepted by the choice parser."""
    out = ""
    n = int(index) + 1
    while n:
        n, rem = divmod(n - 1, 26)
        out = chr(ord("A") + rem) + out
    return out


def parse_choice(text: str, id_map: Mapping[str, str]) -> tuple[str | None, str]:
    """Return (label, why) from a selector reply; label is None when the choice is missing or unknown."""
    matches = _CHOICE.findall(text or "")
    why = _WHY.search(text or "")
    reason = why.group(1).strip() if why else ""
    if not matches:
        return None, reason
    return id_map.get(matches[-1].strip().upper()), reason


def parse_notes(text: str) -> str:
    notes = _NOTES.search(text or "")
    return notes.group(1).strip() if notes else (text or "").strip()


def parse_experience(text: str) -> dict[str, str]:
    """Return {cue, lesson, evidence, confidence?, edits?}, or {} when no supported entry was written."""
    out: dict[str, str] = {}
    match = _EXP.search(text or "")
    if match:
        for line in match.group(1).strip().splitlines():
            if ":" in line:
                key, _, val = line.partition(":")
                key = key.strip().lower()
                if key in ("cue", "lesson", "evidence", "confidence"):
                    out[key] = val.strip()
    if not all(out.get(key) for key in ("cue", "lesson", "evidence")):
        out = {}
    edits = _EDITS.search(text or "")
    if out and edits:
        out["edits"] = edits.group(1).strip()
    return out


def edits_record(text: str) -> str:
    edits = _EDITS.search(text or "")
    return edits.group(1).strip() if edits else ""
