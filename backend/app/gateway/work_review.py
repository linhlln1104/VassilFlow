"""What a review means for the work on the board: its points, and when to stop.

A reviewer names points and sorts each into a kind; the host decides from the
kinds, so a small remark cannot send work back and a broken wish of the owner
cannot pass. A fault that needs a coincidence passes too, so that nobody waits
for it, and is fixed in one ``tidy`` round after the review.

A reviewer hunts for faults, so it also finds some that need a step nobody
spoke of, and its own sorting lets them through. Before its points send work
back, a second look at the same points asks one fact: what has to be done to
the result before the fault shows. What needs such a step becomes ``extra``: it
is not fixed on the agents' own account, and the owner picks from it.

Work goes on while the reviewer's points get solved. It stops when one point
still holds after ``max_review_rounds`` fixes, or when ``max_work_rounds`` runs
are used up.

Everything here is a pure function of a reply or of an item's stored history.
History written before points existed, and a reply that only gives a verdict,
count as one point that holds until the reviewer approves.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from vassilflow.utils.llm_text import decode_json_payload

NOTE, LATER, ELSEWHERE = "note", "later", "elsewhere"
KINDS = ("request", "broken", "contract", ELSEWHERE, LATER, NOTE)
# A fault that shows only after a step that nobody spoke of. Only the host gives this kind, never a reviewer.
EXTRA = "extra"
_WEIGHED = ("request", "broken")
# The entry that opens the one round for the points that did not block.
TIDY = "tidy"
REVIEWS = ("review", "combined_review")
# Characters of a review in a card's reason; its points hold everything.
MAX_NOTES = 6000
_MAX_POINTS = 40
_VERDICT = re.compile(r"```verdict\s*\n?\s*(APPROVE|CHANGES)\s*\n?```", re.IGNORECASE)
_NOTES = re.compile(r"<notes>(.*?)</notes>", re.DOTALL | re.IGNORECASE)
_POINTS = re.compile(r"```points\s*", re.IGNORECASE)
# After these the open points and the rounds count from the start again: the owner
# said something, the lead changed the plan, or the files moved under the work.
_FRESH_START = ("feedback", "continued", "merge_conflict", TIDY)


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
    return [dict(p) for p in points or [] if p.get("kind") not in (NOTE, LATER, EXTRA)]


def to_fix(points: Sequence[Mapping[str, Any]] | None) -> list[dict[str, Any]]:
    """What a worker who gets the work back has to fix: the rare faults too, because the run is spent anyway.

    Not the extra ones: a repair that nobody asked for makes the result larger, and the next review finds faults in the repair.
    """
    return [dict(p) for p in points or [] if p.get("kind") not in (NOTE, EXTRA)]


def rare(points: Sequence[Mapping[str, Any]] | None) -> list[dict[str, Any]]:
    return [dict(p) for p in points or [] if p.get("kind") == LATER]


def lesser(points: Sequence[Mapping[str, Any]] | None) -> list[dict[str, Any]]:
    """What does not send work back: rare faults, faults beyond the request and small remarks."""
    return [dict(p) for p in points or [] if p.get("kind") in (NOTE, LATER, EXTRA)]


def extra(points: Sequence[Mapping[str, Any]] | None) -> list[dict[str, Any]]:
    return [dict(p) for p in points or [] if p.get("kind") == EXTRA]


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
    points = to_fix(review.get("points"))
    return points_text(points) if points else review.get("notes") or ""


def finished(entry: Mapping[str, Any]) -> bool:
    """Whether this is a work run that did its work, and did not end with an error, a timeout or a question."""
    return entry.get("kind") == "work" and entry.get("status") == "success" and not entry.get("question")


def _entries(history: Sequence[Mapping[str, Any]] | None, kind: str) -> tuple[Mapping[str, Any] | None, bool]:
    """The last review of ``kind`` that decided something, and whether the count started again after it.

    A round for the rare faults stands for the review that left them.
    """
    fresh = False
    for entry in reversed(history or []):
        if entry.get("kind") == kind and entry.get("decision") or entry.get("kind") == TIDY and kind == "review":
            return entry, fresh
        if entry.get("kind") == "taken":
            # The owner took what was open, so nothing of it is left to answer.
            return None, True
        fresh = fresh or entry.get("kind") in _FRESH_START
    return None, True


def standing(history: Sequence[Mapping[str, Any]] | None, kind: str = "review") -> list[dict[str, Any]]:
    """What the last review asked for, each point with ``tries``: how many reviews in a row raised it since the count last started."""
    entry, fresh = _entries(history, kind)
    if entry is None or entry.get("decision") != "CHANGES" and entry.get("kind") != TIDY:
        return []
    points = to_fix(entry.get("points")) or [{"kind": "request", "file": "", "problem": entry.get("notes") or "", "proof": "", "fix": "", "tries": entry.get("tries") or 1}]
    return [{**p, "tries": 0 if fresh else p.get("tries") or 1} for p in points]


def remarks(history: Sequence[Mapping[str, Any]] | None, kind: str = "review") -> list[dict[str, Any]]:
    """The points of the last review that nobody was asked to fix."""
    entry, _ = _entries(history, kind)
    entry = entry or {}
    if entry.get("decision") == "APPROVE":
        return lesser(entry.get("points"))
    return [*small(entry.get("points")), *extra(entry.get("points"))]


def tidied(history: Sequence[Mapping[str, Any]] | None) -> bool:
    """Whether the work had its round for rare faults since the owner last said something about it."""
    return next((entry.get("kind") == TIDY for entry in reversed(history or []) if entry.get("kind") in (TIDY, "feedback")), False)


def to_tidy(history: Sequence[Mapping[str, Any]] | None) -> list[dict[str, Any]]:
    """The points of an approved result that holds rare faults and had no round for them yet."""
    entry, _ = _entries(history, "review")
    if entry is None or entry.get("decision") != "APPROVE" or not rare(entry.get("points")) or tidied(history):
        return []
    return [dict(point) for point in entry["points"]]


def count_tries(points: Sequence[Mapping[str, Any]], earlier: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The points of a new review; one that names an earlier point by number is marked ``again`` and goes on with its count."""
    counted = []
    for point in points:
        point = dict(point)
        again = point.pop("again", None)
        if point["kind"] not in (NOTE, EXTRA):
            held = again is not None and 1 <= again <= len(earlier)
            # A rare fault may stand for long. Its count starts when it begins to block.
            before = earlier[again - 1]["tries"] if held and earlier[again - 1].get("kind") != LATER else 0
            point |= {**({"again": True} if held else {}), "tries": before + 1}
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


def solved(history: Sequence[Mapping[str, Any]] | None, still_open: int, kind: str = "review") -> int:
    """How many of the points that the reviews of an item raised no longer hold."""
    raised = sum(1 for entry in history or [] if entry.get("kind") == kind for point in blocking(entry.get("points")) if not point.get("again"))
    return max(0, raised - still_open)


# Measure on saved reviews before you change it; see WORK_BOARD.md. Asked for an opinion, whether a
# point belongs to the request, a model sides with the reviewer. Asked for this fact, it does not.
WEIGH_RULES = """A reviewer found faults in a result that a worker made for an owner. For each fault, say what somebody has to do with the delivered result before the fault shows.
Do not judge how bad it is, and do not argue that the fault is real.

Look at every step that the fault needs. First decide whether one of them is `other`:

- `other`: a step that neither the owner's words nor the result's own guide speaks of, such as
  an entry that cannot be true or that contradicts the rest of the data, also when the owner spoke of entering or changing such values;
  renaming, sorting, rebuilding or extending the data, or changing what ties its parts together;
  changing files, storage, code or the clock behind the program's back;
  or running a helper script that the worker left behind, when the owner asked only for what it made.
  That a cell, a file or a field can be changed does not make the change expected.
  But a step that the result's own guide tells its user to take is never `other`, also when it adds or extends something.
  And when the owner's later words ask for the very case that the fault is about, such as a wrong entry that has to be caught, its steps are `named`. Later words about one case ask for no other.

When no step is `other`, take the first that fits:

- `nothing`: it shows when the result is opened, read, run or tested as delivered. A part that is missing, wrong or does not start is also `nothing`.
- `named`: an action that the owner's words name, with entries that make sense. Quote the words. Words about one action name only that action.
- `offered`: what the result offers its user on purpose, with entries that make sense: a button, a form, a command, typing, a paste, a call from another part of the program, a step of its own guide.
  So is what everybody does with such a program: reload, go back, use the keyboard or a phone.

A fault that hides behind another one counts as if that one were fixed already.
Answer only with a JSON list, one entry per fault in order: [{"n": 1, "is": "other|nothing|named|offered", "why": "the action, in a few words, in the language of the points"}]"""


def to_weigh(points: Sequence[Mapping[str, Any]]) -> list[int]:
    """The places of the points that only the reviewer's judgement makes block: a call that fails, or files that a part may not change, are facts."""
    return [place for place, point in enumerate(points) if point.get("kind") in _WEIGHED]


def weigh_text(points: Sequence[Mapping[str, Any]], *, words: str, task: str | None = None) -> str:
    """What the second look reads: what the owner said, the task of a subtask, and the points without the reviewer's sorting."""
    listed = [f"{number}. {point.get('file') or ''}: {point['problem']}\n   Proof: {point.get('proof') or ''}" for number, point in enumerate(points, 1)]
    return "\n".join([words.rstrip(), "", *(["## The task of this part", task, ""] if task else []), "## The points", *listed])


def weighed(points: Sequence[Mapping[str, Any]], answer: str) -> list[dict[str, Any]]:
    """The points of a review after the second look at those of ``to_weigh``; raises ValueError when its answer cannot be read."""
    places, entries = to_weigh(points), decode_json_payload(answer)
    if not isinstance(entries, list) or [entry.get("n") if isinstance(entry, Mapping) else None for entry in entries] != list(range(1, len(places) + 1)):
        raise ValueError("the answer does not name every point once, in order")
    if any(entry.get("is") not in ("other", "nothing", "named", "offered") for entry in entries):
        raise ValueError("the answer holds an unknown word")
    found = [dict(point) for point in points]
    for place, entry in zip(places, entries, strict=True):
        if entry["is"] == "other":
            found[place] |= {"kind": EXTRA, "when": str(entry.get("why") or "").strip()[:300]}
    return found


def review_rules(*, subtask: bool, siblings: bool, earlier: bool, limits: str | None, rare: bool = True, waited_for: bool = False) -> list[str]:
    """How a reviewer looks, sorts and answers. Measure on saved reviews before you change it; see WORK_BOARD.md."""
    if subtask:
        source = (
            "Check the result against the owner's words below and the task of this subtask, not against your taste. "
            "The lead wrote the task from the owner's request and can have left something out or changed it: where they differ, the owner's words hold."
        )
    else:
        source = "Check the result against the owner's words below, not against your taste. Where the owner said something later that differs, the later words hold."
    subject = "this subtask" if subtask else "the result"
    firm = "four" if subtask else "three"
    clash = "" if rare else " Two users who act at the same moment are a real case when money, stock or access ends up wrong; any other clash between them is a `note`."
    if rare:
        broken = (
            "- `broken`: one person who uses it as intended, step by step, gets a wrong result, loses or exposes data, is locked out or cannot finish; "
            "or the program or its tests do not start, or a host check fails because of this work. Give the steps and what happens."
        )
        later = [
            "- `later`: a true fault that shows only when two things meet in time: two windows or people at the same moment, a click or an answer that comes while another is still on its way, "
            "a connection or a read that fails at one certain moment, "
            "or data that another window changed or restored in between. Also a step of a guide that is unclear, wrong or cannot be repeated, unless the reader loses data by it. "
            "It is `later` also when money or stock is at stake. The work passes with it, and the worker fixes all of them in one round soon after, so name each one here. "
            "A fault that is reached by steps one after another, with every answer there before the next step, is never `later`, however seldom the steps are: "
            "something overdue, a part of an order, a change of mind, a date in the past, a second try after an error, a list that is drawn again, or one click that does its work twice."
        ]
        unsure = [
            f"When you are not sure that a point is one of the first {firm} or `later`, it is a `note`. A `note` never sends the work back: the host keeps it for the owner.",
            *(["Open subtasks wait for this one. A fault whose repair would change how they have to call it, or the data that they read, is `contract`, also when it is rare."] if waited_for else []),
        ]
    else:
        broken = "- `broken`: it fails or loses, mixes up or exposes data when it is used as intended, or a host check fails because of this work. Give the steps and what happens."
        later = []
        unsure = [
            f"When you are not sure that a point is one of the first {firm}, it is a `note`. A `note` never sends the work back: the host keeps it for the owner.",
        ]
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
        broken,
        "- `contract`: it does not fit how another part of the program calls it or is called, so that call fails.",
        *(["- `elsewhere`: this subtask needs something from files that its task does not let it change, or the owner's words are broken there."] if subtask else []),
        *later,
        "- `note`: everything else, such as a function that nobody asked for, an unlikely input"
        + (" (a price of sixteen digits)" if rare else "")
        + ", a missing convenience, an old database that does not exist, a test that failed before this work, wording, or style.",
        "A case that you thought of yourself blocks only when the owner's words, or the code, tests or data that were there before this work, already deal with it. "
        "A value that a function takes only because nobody refuses it, such as a price below zero, is not such a case: that point is a `note`, also when you can quote words of the owner that it would touch." + clash,
        *unsure,
        *(["What belongs to an open subtask of another agent is not a point at all."] if siblings else []),
        *([f"{limits} A run that could not happen is not a point, even when the task asks for it. Follow the code by reading it instead."] if limits else []),
        "",
        "End your reply with the points, exactly in this form, and `[]` when there are none:",
        "```points",
        '[{"kind": "' + "|".join(k for k in KINDS if (subtask or k != ELSEWHERE) and (rare or k != LATER)) + '", "file": "...", "problem": "...", "proof": "the owner\'s words, or the steps and what happens", "fix": "..."}]',
        "```",
        "Write them in the language of the work item.",
    ]
