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
# and the reply parsers are kept; a result can be files or an answer in the chat.

"""The record of one rollout, and the parsers for what the selector and the reflection reply."""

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
    # Those of ``changed`` that the run removed.
    deleted: list[str] = field(default_factory=list)
    final_text: str = ""
    error: str = ""
    seconds: float = 0.0
    # Files the run presented in the chat, as sandbox paths.
    artifacts: list[str] = field(default_factory=list)
    # Every model token of the run; 0 when the host has no usage for it.
    tokens: int = 0
    # What the host's own check of the result says; see ``product.assess``.
    product: str = "none"
    problems: list[dict[str, str]] = field(default_factory=list)
    verified: bool = False
    # The rollout whose result this is, when an equal harness was not run again.
    reused: str | None = None
    # Whether the run opened the harness's parts; see ``component_use``.
    components: list[dict[str, Any]] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        """Whether the host may offer the result. A file change alone never says so."""
        return self.product == "valid"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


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
