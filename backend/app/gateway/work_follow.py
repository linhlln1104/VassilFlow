"""What a finished item on the board leaves undone, and the item that goes on with it.

A result can be taken with points that nobody fixed. They stay on the finished
card, where its owner picks some and opens a new item for them. Both items keep
the link in their history: ``follows`` on the new one, ``followed`` with the
IDs of the picked points on the earlier one. Nothing here starts work or calls a
model, and no agent can open such an item.

All functions are pure functions of stored items.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Any

from app.gateway.work_checks import CHECKS, gone, ran
from app.gateway.work_review import blocking, extra, rare, small

FOLLOWS, FOLLOWED = "follows", "followed"
# The kind of a point for what was broken before the work too. A reviewer cannot use it.
BEFORE = "before"
# How a run ends for its owner: "ready" waits for them, "done" went through without a chat.
_RESULTS = ("ready", "done")
# After these the result before them is no longer the last word.
_WENT_ON = ("work", "merged", "feedback", "declined")
_MAX_LEFT = 60


def _point_id(point: Mapping[str, Any]) -> str:
    """The same for the same words, so that a click still means the point that its owner saw."""
    named = [point.get(field) or "" for field in ("key", "kind", "file", "problem")]
    return hashlib.sha256(json.dumps(named, ensure_ascii=False).encode()).hexdigest()[:12]


def _last_run(entries: Sequence[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    """The tests and the pages as they last ran, from ``entries`` with the newest first; a later run that could not happen says nothing."""
    runs = [entry.get("checks") or {} for entry in entries]
    return {part: next((run[part] for run in runs if ran(run.get(part))), {}) for part in ("tests", "pages")}


def _open_points(result: Mapping[str, Any], reruns: Sequence[Mapping[str, Any]], last_run: Mapping[str, Any]) -> list[dict[str, Any]]:
    """What still blocked when the owner took the result, what they had taken in a part before, and what broke when they ran it themselves.

    A later run can show that a failure is gone. Only the owner can say that
    about a reviewer's point, so it stays.
    """
    found = [*blocking(result.get("objection_points")), *blocking(result.get("points")), *(point for rerun in reruns for point in blocking(rerun.get("points")))]
    if result.get("objection") and not result.get("objection_points"):
        # From before points existed.
        found.insert(0, {"kind": "request", "problem": str(result["objection"])[:1500]})
    return [point for point in found if not gone(point, last_run)]


def _broken_before(checks: Mapping[str, Any]) -> list[dict[str, Any]]:
    tests, pages = checks.get("tests") or {}, checks.get("pages") or {}
    return [
        *({"kind": BEFORE, "file": name.split("::")[0], "problem": name} for name in tests.get("old_failures") or []),
        *({"kind": BEFORE, "file": one.get("page") or "", "problem": one.get("text") or ""} for one in pages.get("old") or []),
    ]


def left_over(history: Sequence[Mapping[str, Any]] | None) -> list[dict[str, Any]]:
    """The points that the last result of a finished item leaves: open ones, rare faults, what was broken before, those beyond the request, then small ones.

    Empty when the agents or the owner went on after that result, and for work
    from before the board kept points.
    """
    result, reruns = None, []
    for entry in reversed(history or []):
        kind = entry.get("kind")
        if kind == CHECKS:
            reruns.append(entry)
        if kind in _RESULTS:
            result = entry
            break
        if kind in _WENT_ON:
            return []
    if result is None:
        return []
    last_run = _last_run([*reruns, result])
    left: dict[tuple[str, str], dict[str, Any]] = {}
    for point in [*_open_points(result, reruns, last_run), *rare(result.get("points")), *_broken_before(last_run), *extra(result.get("points")), *small(result.get("points"))]:
        if not point.get("problem"):
            continue
        shown = {field: point.get(field) or "" for field in ("key", "kind", "file", "problem", "proof", "fix", "when")}
        # One test can fail with another message each time.
        left.setdefault((shown["file"], point.get("test") or shown["problem"]), {"id": _point_id(shown), **shown})
    return list(left.values())[:_MAX_LEFT]


def in_chat(item: Mapping[str, Any]) -> bool:
    """Whether the chat that an item came from has its latest files.

    Work that its owner closed by hand left them in its session. An item that
    never ran has no session, so there is only the chat.
    """
    if not item.get("source_thread_id"):
        return False
    last = next((entry for entry in reversed(item.get("history") or []) if entry.get("kind") in ("accepted", *_WENT_ON)), {})
    return last.get("delivered") is True or not item.get("home_thread_id")


def bases(item: Mapping[str, Any]) -> list[str]:
    """The IDs of the items whose results this one builds on. A subtask has siblings there instead."""
    return [] if item.get("parent_id") is not None else list(item.get("depends_on") or [])


def base_state(base: Mapping[str, Any] | None) -> str:
    """How far an item is for one that builds on it: "open", "ready", or "gone" when its files never come.

    Work that its owner closed by hand never brought its files to the chat.
    """
    if base is None or base["status"] == "cancelled":
        return "gone"
    if base["status"] != "done":
        return "open"
    return "ready" if in_chat(base) else "gone"


def linked_items(item: Mapping[str, Any]) -> set[str]:
    """The IDs of the item that this one goes on with, of those that go on with this one, and of those that it builds on."""
    return set(bases(item)) | {entry["item"] for entry in item.get("history") or [] if entry.get("kind") in (FOLLOWS, FOLLOWED) and entry.get("item")}


def link_view(item: Mapping[str, Any], others: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """The fields of an item's card about its links and about what it leaves.

    ``others`` holds the linked items that still exist; without it nothing is
    known about them, and every link counts. A point goes back to the owner when
    the item that took it was dropped or deleted.
    """
    follows, followed, given = None, [], {}
    for entry in item.get("history") or []:
        if entry.get("kind") not in (FOLLOWS, FOLLOWED):
            continue
        other = {} if others is None else others.get(entry["item"])
        if entry["kind"] == FOLLOWS:
            # A deleted item still says where the work came from, but opens nothing.
            follows = {"id": None if other is None else entry["item"], "key": entry.get("key") or ""}
        elif other is not None and other.get("status") != "cancelled":
            followed.append({"id": entry["item"], "key": entry.get("key") or "", "title": other.get("title") or "", "status": other.get("status")})
            given.update(dict.fromkeys(entry.get("points") or [], entry["item"]))
    waits_for = [{"id": base["id"], "key": f"VF-{base['number']}", "title": base["title"], "state": base_state(base)} for other in bases(item) if (base := (others or {}).get(other))]
    left = left_over(item.get("history")) if item.get("status") == "done" else []
    return {"waits_for": waits_for, "follows": follows, "followed_by": followed, "files_in_chat": in_chat(item), "left": [{**point, "given_to": given.get(point["id"])} for point in left]}
