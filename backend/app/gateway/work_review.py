"""What a review means for the work on the board: its points, and when to stop.

A reviewer names points and sorts each into a kind; the host decides from the
kinds, so a small remark cannot send work back and a broken wish of the owner
cannot pass. Work goes on while the reviewer's points get solved. It stops when
one point still holds after ``max_review_rounds`` fixes, or when
``max_work_rounds`` runs are used up.

Everything here is a pure function of a reply or of an item's stored history.
History written before points existed, and a reply that only gives a verdict,
count as one point that holds until the reviewer approves.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

NOTE, ELSEWHERE = "note", "elsewhere"
KINDS = ("request", "broken", "contract", ELSEWHERE, NOTE)
REVIEWS = ("review", "combined_review")
# Characters of a review in a card's reason; its points hold everything.
MAX_NOTES = 6000
_MAX_POINTS = 40
_VERDICT = re.compile(r"```verdict\s*\n?\s*(APPROVE|CHANGES)\s*\n?```", re.IGNORECASE)
_NOTES = re.compile(r"<notes>(.*?)</notes>", re.DOTALL | re.IGNORECASE)
_POINTS = re.compile(r"```points\s*", re.IGNORECASE)
# After these the open points and the rounds count from the start again: the owner
# said something, the lead changed the plan, or the files moved under the work.
_FRESH_START = ("feedback", "continued", "merge_conflict")


def _points_block(text: str) -> list[dict[str, Any]] | None:
    """The points of a reply, or None without a block; raises ValueError with what a retry should fix."""
    opened = list(_POINTS.finditer(text))
    if not opened:
        return None
    try:
        # Not up to the closing fence: a fix may quote code that has fences of its own.
        data, _ = json.JSONDecoder().raw_decode(text, opened[-1].end())
    except json.JSONDecodeError as exc:
        raise ValueError(f"the points block is not JSON: {exc}") from exc
    if not isinstance(data, list):
        raise ValueError("the points block must be a JSON list")
    points = []
    for number, entry in enumerate(data[:_MAX_POINTS], 1):
        if not isinstance(entry, Mapping):
            raise ValueError(f"point {number} is not an object")
        kind = str(entry.get("kind") or "").strip().lower()
        if kind not in KINDS:
            raise ValueError(f"point {number} has the kind {kind or 'nothing'}; use one of: {', '.join(KINDS)}")
        point = {"kind": kind, **{field: str(entry.get(field) or "").strip()[:limit] for field, limit in (("file", 300), ("problem", 1500), ("proof", 1500), ("fix", 1500))}}
        if not point["problem"]:
            raise ValueError(f"point {number} names no problem")
        again = entry.get("again")
        points.append({**point, **({"again": again} if type(again) is int else {})})
    return points


def parse_review(text: str) -> tuple[str | None, str, list[dict[str, Any]] | None]:
    """The decision (APPROVE, CHANGES or None), the reviewer's words, and its points when it sorted them."""
    text = text or ""
    matches = _VERDICT.findall(text)
    verdict = matches[-1].upper() if matches else None
    try:
        points = _points_block(text)
    except ValueError:
        if verdict is None:
            raise
        points = None
    if points is not None:
        return "CHANGES" if blocking(points) else "APPROVE", "", points
    notes = _NOTES.search(text)
    return verdict, (notes.group(1).strip() if notes else _VERDICT.sub("", text).strip())[:MAX_NOTES], None


def blocking(points: Sequence[Mapping[str, Any]] | None) -> list[dict[str, Any]]:
    return [dict(p) for p in points or [] if p.get("kind") != NOTE]


def small(points: Sequence[Mapping[str, Any]] | None) -> list[dict[str, Any]]:
    return [dict(p) for p in points or [] if p.get("kind") == NOTE]


def points_text(points: Sequence[Mapping[str, Any]]) -> str:
    """Numbered, so that the next review can say which of them it raises again."""
    lines = []
    for number, point in enumerate(points, 1):
        lines.append(f"{number}. {f'{point["file"]}: ' if point.get('file') else ''}{point.get('problem') or ''}")
        lines += [f"   {label}: {point[field]}" for label, field in (("Why", "proof"), ("Fix", "fix")) if point.get(field)]
    return "\n".join(lines)


def review_text(review: Mapping[str, Any]) -> str:
    """Everything a stored review asks for; its ``notes`` may be cut."""
    points = blocking(review.get("points"))
    return points_text(points) if points else review.get("notes") or ""


def finished(entry: Mapping[str, Any]) -> bool:
    """Whether this is a work run that did its work, and did not end with an error, a timeout or a question."""
    return entry.get("kind") == "work" and entry.get("status") == "success" and not entry.get("question")


def _entries(history: Sequence[Mapping[str, Any]] | None, kind: str) -> tuple[Mapping[str, Any] | None, bool]:
    """The last review of ``kind`` that decided something, and whether the count started again after it."""
    fresh = False
    for entry in reversed(history or []):
        if entry.get("kind") == kind and entry.get("decision"):
            return entry, fresh
        if entry.get("kind") == "taken":
            # The owner took what was open, so nothing of it is left to answer.
            return None, True
        fresh = fresh or entry.get("kind") in _FRESH_START
    return None, True


def standing(history: Sequence[Mapping[str, Any]] | None, kind: str = "review") -> list[dict[str, Any]]:
    """The blocking points of the last review, each with ``tries``: how many reviews in a row raised it since the count last started."""
    entry, fresh = _entries(history, kind)
    if entry is None or entry.get("decision") != "CHANGES":
        return []
    points = blocking(entry.get("points")) or [{"kind": "request", "file": "", "problem": entry.get("notes") or "", "proof": "", "fix": "", "tries": entry.get("tries") or 1}]
    return [{**p, "tries": 0 if fresh else p.get("tries") or 1} for p in points]


def remarks(history: Sequence[Mapping[str, Any]] | None, kind: str = "review") -> list[dict[str, Any]]:
    """The small points of the last review."""
    entry, _ = _entries(history, kind)
    return small((entry or {}).get("points"))


def count_tries(points: Sequence[Mapping[str, Any]], earlier: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The points of a new review; one that names an earlier point by number is marked ``again`` and goes on with its count."""
    counted = []
    for point in points:
        point = dict(point)
        again = point.pop("again", None)
        if point["kind"] != NOTE:
            held = again is not None and 1 <= again <= len(earlier)
            point |= {"again": True, "tries": earlier[again - 1]["tries"] + 1} if held else {"tries": 1}
        counted.append(point)
    return counted


def rounds_used(history: Sequence[Mapping[str, Any]] | None) -> int:
    """Finished work runs since the count last started."""
    used = 0
    for entry in reversed(history or []):
        if entry.get("kind") in _FRESH_START:
            break
        used += finished(entry)
    return used


def solved(history: Sequence[Mapping[str, Any]] | None, still_open: int) -> int:
    """How many of the points that the reviews of an item raised no longer hold."""
    raised = sum(1 for entry in history or [] if entry.get("kind") == "review" for point in blocking(entry.get("points")) if not point.get("again"))
    return max(0, raised - still_open)


def review_rules(*, subtask: bool, siblings: bool, earlier: bool, limits: str | None) -> list[str]:
    """How a reviewer looks, sorts and answers. Measure on saved reviews before you change it; see WORK_BOARD.md."""
    if subtask:
        source = (
            "Check the result against the owner's words below and the task of this subtask, not against your taste. "
            "The lead wrote the task from the owner's request and can have left something out or changed it: where they differ, the owner's words hold."
        )
    else:
        source = "Check the result against the owner's words below, not against your taste. Where the owner said something later that differs, the later words hold."
    subject = "this subtask" if subtask else "the result"
    return [
        source,
        "Look twice, for two different things: first what the owner asked for and is missing or different; "
        "then use the result step by step as each of its users would, change a choice, go back, repeat an action, and look for what fails, mixes up or loses data. "
        "Raise everything you find in this one reply: a point that you see only next time costs the worker another run.",
        *(
            [
                "The last review's points are in the brief with their numbers. Check each of them in the files first. "
                'Raise one that still holds again, with its kind and `"again": <its number>`, also when only a part of it is left; leave out what is solved.'
            ]
            if earlier
            else []
        ),
        "",
        "Sort every point you raise into one kind:",
        f"- `request`: {subject + "'s work" if subtask else subject} breaks something the owner asked for. Quote the owner's words.",
        "- `broken`: it fails or loses, mixes up or exposes data when it is used as intended, or a host check fails because of this work. Give the steps and what happens.",
        "- `contract`: it does not fit how another part of the program calls it or is called, so that call fails.",
        *(["- `elsewhere`: this subtask needs something from files that its task does not let it change, or the owner's words are broken there."] if subtask else []),
        "- `note`: everything else, such as a function that nobody asked for, an unlikely input, a missing convenience, an old database that does not exist, a test that failed before this work, wording, or style.",
        f"When you are not sure that a point is one of the first {'four' if subtask else 'three'}, it is a `note`. A `note` never sends the work back: the host keeps it for the owner.",
        *(["What belongs to an open subtask of another agent is not a point at all."] if siblings else []),
        *([f"{limits} A run that could not happen is not a point, even when the task asks for it. Follow the code by reading it instead."] if limits else []),
        "",
        "End your reply with the points, exactly in this form, and `[]` when there are none:",
        "```points",
        '[{"kind": "' + "|".join(k for k in KINDS if subtask or k != ELSEWHERE) + '", "file": "...", "problem": "...", "proof": "the owner\'s words, or the steps and what happens", "fix": "..."}]',
        "```",
        "Write them in the language of the work item.",
    ]
