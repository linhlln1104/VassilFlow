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
# Modified for VassilFlow from harness2/core/ledger.py: entries record wall
# seconds instead of dollars (local models have no price), the base rollouts
# count once per experiment, a result that is reused instead of run again is an
# entry of its own, and the ledger serializes to the experiment record.

"""Budget accounting: R = 4k rollouts and P = 3k improvement sessions.

``k`` base rollouts, ``2k`` candidate rollouts (INV and DOM) and ``k`` final
rollouts make ``R = 4k``. ``k`` INV, ``k`` DOM and ``k`` composing sessions make
``P = 3k``. Selection and reflection are recorded outside this identity. Retries of a
session count as attempts of the same entry, never as new entries. The identity
holds for the reference method; the optimized one may leave steps out.
"""

from __future__ import annotations

from dataclasses import dataclass, field


def expected_rollouts(k: int, *, focused: bool = False) -> int:
    """R = 4k: k base + 2k candidates + k finals. Focused: k + 1 base and k rounds."""
    return 2 * int(k) + 1 if focused else 4 * int(k)


def expected_sessions(k: int, *, focused: bool = False) -> int:
    """P = 3k: k INV + k DOM + k compositions. Focused: one merged session a round."""
    return int(k) if focused else 3 * int(k)


class BudgetError(AssertionError):
    """The ledger did not land on the budget identity."""


@dataclass
class Entry:
    kind: str
    label: str
    seconds: float = 0.0
    attempts: int = 1


@dataclass
class Ledger:
    """Everything one experiment spent, recorded as it happens."""

    k: int
    entries: list[Entry] = field(default_factory=list)
    focused: bool = False

    def rollout(self, label: str, seconds: float = 0.0) -> None:
        self.entries.append(Entry("rollout", label, round(seconds, 3)))

    def session(self, label: str, seconds: float = 0.0, *, attempts: int = 1) -> None:
        self.entries.append(Entry("session", label, round(seconds, 3), attempts=attempts))

    def extra(self, label: str, seconds: float = 0.0, *, attempts: int = 1) -> None:
        """Selection and reflection: spent, but outside the R/P identity."""
        self.entries.append(Entry("extra", label, round(seconds, 3), attempts=attempts))

    def reused(self, label: str) -> None:
        """A rollout that did not run because an equal harness already had."""
        self.entries.append(Entry("reused", label))

    @property
    def R(self) -> int:
        return sum(1 for e in self.entries if e.kind == "rollout")

    @property
    def P(self) -> int:
        return sum(1 for e in self.entries if e.kind == "session")

    @property
    def seconds(self) -> float:
        return round(sum(e.seconds for e in self.entries), 3)

    def labels(self, kind: str) -> list[str]:
        return [e.label for e in self.entries if e.kind == kind]

    def assert_identity(self) -> None:
        """Raise unless the entries show exactly R=4k and P=3k with no duplicate label.

        Duplicates are checked before the counts, because a duplicate can satisfy them.
        """
        want_r, want_p = expected_rollouts(self.k, focused=self.focused), expected_sessions(self.k, focused=self.focused)
        rl, sl = self.labels("rollout"), self.labels("session")
        dupes = sorted({label for label in rl if rl.count(label) > 1} | {label for label in sl if sl.count(label) > 1})
        if not dupes and self.R == want_r and self.P == want_p:
            return
        detail = [f"k={self.k}: R={self.R} (want {want_r}), P={self.P} (want {want_p})"]
        if dupes:
            detail.append(f"duplicate labels {dupes}: two stages wrote the same label, so one result was lost")
        raise BudgetError("; ".join(detail))

    def to_dict(self) -> dict:
        return {
            "k": self.k,
            "R": self.R,
            "expected_R": expected_rollouts(self.k, focused=self.focused),
            "P": self.P,
            "expected_P": expected_sessions(self.k, focused=self.focused),
            "session_attempts": sum(e.attempts for e in self.entries if e.kind == "session"),
            "seconds": self.seconds,
            "entries": [{"kind": e.kind, "label": e.label, "seconds": e.seconds, "attempts": e.attempts} for e in self.entries],
        }
