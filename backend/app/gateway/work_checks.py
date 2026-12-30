"""The server's own runs of a result on the work board: what they mean for the work.

After every step that ends well the board runs the project's tests and opens its
pages itself (``vassilflow.sandbox.project_checks``). What the step broke goes back
to the agent at once, as points like a reviewer's, so that no review is spent on
what a machine can see. Everything else is only told: to the reviewer in the
brief, to the owner on the card.

An entry of the kind ``checks`` in an item's history holds one such run. All
functions here are pure.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from typing import Any

from vassilflow.sandbox.project_checks import error_line, not_run

CHECKS = "checks"
# Who a point comes from, in the reason of a stopped item.
SERVER = "The server's own check"
# How the ``test`` of a point about a page starts; every other one is a test's own name.
_PAGE = "page "
_MAX_POINTS = 10
_MAX_SHOWN = 20
_REASONS = {
    "no_project": "the item belongs to no project",
    "off": "the project's owner has not switched checks on",
    "no_tests": "no tests were found for the changed files",
    "unavailable": "the test environment could not run them",
    "timeout": "they did not end in time",
    "too_big": "the project is too large for the test environment",
    "missing_library": "the test environment lacks a library",
    "no_entry": "it is not clear how the program starts",
    "no_start": "the program does not start in the test environment",
    "outside": "they need the internet or another service, which the test environment does not have",
    "no_tables": "the program starts with an empty database, and its tables have to be made by something that runs before it",
    "before": "the state before this work could not be run, so nobody knows whether the errors are new",
}


def checks_entry(tests: Mapping[str, Any], pages: Mapping[str, Any] | None = None, *, earlier: Sequence[Mapping[str, Any]] = (), blocks: bool = True, settled: Collection[str] = ()) -> dict[str, Any]:
    """The history entry of one run, without the kind. ``pages`` is None when the result has none.

    ``earlier`` are the open points of the run before, so that what still fails
    goes on with its count. Without ``blocks`` a failure is only told: the part
    that it needs may still be with another agent. ``settled`` are the errors
    that the owner has taken as they are.
    """
    failed = [_test_point(one) for one in tests.get("broken") or []] + [_page_point(one) for one in (pages or {}).get("problems") or []]
    broken = [point for point in failed if point["test"] not in settled]
    shown = {"tests": {key: value for key, value in tests.items() if key != "broken"}}
    if tests.get("broken"):
        shown["tests"]["failed_tests"] = [one["test"] for one in tests["broken"]][:_MAX_SHOWN]
    if pages:
        shown["pages"] = {**pages, **{key: [{"page": one["page"], "text": one["text"]} for one in pages[key]] for key in ("problems", "unsure", "old") if key in pages}}
    entry: dict[str, Any] = {"decision": None, "checks": shown}
    if tests["state"] != "not_run":
        entry["tests"] = tests["state"]
    if any(part["state"] != "not_run" for part in shown.values()):
        # Tests that could not run say nothing, also when all the others passed.
        entry["decision"] = ("CHANGES" if blocks else None) if broken else None if failed or tests.get("missing") or tests.get("offline") else "APPROVE"
    numbers = {point.get("test"): number for number, point in enumerate(earlier, 1)}
    entry["points"] = [{**point, **({"again": numbers[point["test"]]} if point["test"] in numbers else {})} for point in broken[:_MAX_POINTS]]
    return entry


def _test_point(broken: Mapping[str, str]) -> dict[str, Any]:
    line = error_line(broken["error"])
    return {"kind": "broken", "test": broken["test"], "file": broken["test"].split("::")[0], "problem": f"{broken['test']}: {line}" if line else broken["test"], "proof": broken["error"], "fix": ""}


def _page_name(error: Mapping[str, str]) -> str:
    return f"{_PAGE}{error['page']}: {error['text']}"


def _page_point(broken: Mapping[str, str]) -> dict[str, Any]:
    name = _page_name(broken)
    return {"kind": "broken", "test": name, "file": broken["page"], "problem": name, "proof": broken.get("proof") or "Open the page in a browser", "fix": ""}


def ran(part: Mapping[str, Any] | None) -> bool:
    """Whether a run of the tests or the pages says anything about them."""
    return bool(part) and part.get("state") != "not_run"


def gone(point: Mapping[str, Any], checks: Mapping[str, Any]) -> bool:
    """Whether the run ``checks`` shows that the failure in a point is fixed; False for a reviewer's point, and when that run cannot tell."""
    if not (name := point.get("test")):
        return False
    if name.startswith(_PAGE):
        pages = checks.get("pages")
        return ran(pages) and name not in {_page_name(one) for key in ("problems", "unsure") for one in pages.get(key) or []}
    tests = checks.get("tests") or {}
    failing = tests.get("failed_tests") or []
    # An agent's own run names no tests, and a long list is cut.
    return name not in failing and (tests.get("state") == "passed" or 0 < len(failing) < _MAX_SHOWN)


def checks_text(checks: Mapping[str, Any]) -> str:
    """What the server's run found, for a reviewer or a lead."""
    return "\n".join([tests_text(checks["tests"]), *([pages_text(checks["pages"])] if checks.get("pages") else [])])


def pages_text(pages: Mapping[str, Any]) -> str:
    detail = f" ({pages['detail']})" if pages.get("detail") else ""
    if pages["state"] == "not_run":
        lines = [f"The server could not judge the pages: {_REASONS.get(pages.get('why') or '', 'unknown reason')}{detail}."]
    else:
        opened = ", ".join(pages.get("opened") or [])
        found = f"{len(pages['problems'])} errors because of this work" if pages.get("problems") else "no new errors"
        lines = [f"The server opened these pages without signing in or clicking: {opened}. It found {found}." if opened else f"The server read the pages' scripts or started the program: {found}."]
    lines += [f"- {one['page']}: {one['text']}" for one in (*(pages.get("problems") or []), *(pages.get("unsure") or []))]
    lines += [f"- Broken before this work too, so it is not its fault: {one['page']}: {one['text']}" for one in pages.get("old") or []]
    if pages.get("outside"):
        lines.append(f"- Addresses that the pages call outside the program: {', '.join(pages['outside'])}")
    return "\n".join(lines)


def tests_text(tests: Mapping[str, Any]) -> str:
    """What the server's run of the tests found, for a reviewer or a lead."""
    if tests["state"] == "not_run":
        detail = f" ({tests['detail']})" if tests.get("detail") else ""
        # A run that hangs or finds no tests any more can well come from the work.
        blame = " Find out whether this work is the reason." if tests.get("why") in ("timeout", "no_tests", "before", "missing_library") else " That is no fault of this work."
        lines = [f"The server could not run the tests: {_REASONS.get(tests.get('why') or '', 'unknown reason')}{detail}.{blame}"]
    else:
        lines = [f"The server ran the tests in {tests.get('folder') or 'the project'} on this result: {tests.get('passed', 0)} passed, {tests.get('failed', 0)} failed because of this work."]
    for key, meaning in (
        ("old_failures", "Failed before this work too, so they are not its fault"),
        ("removed", "Passed before and are gone now; find out whether the task is the reason"),
        ("skipped", "Passed before and are skipped now; find out whether the task is the reason"),
        ("unstable", "Failed once and passed once on the same files"),
        ("offline", "Need the internet or another service, which the test environment does not have, so nobody knows whether they work"),
        ("unclear", "Fail now, and nobody knows whether they did before"),
        ("missing", "Neither the project nor the test environment has these modules, so some tests could not run; find out whether this work should have written them"),
    ):
        if tests.get(key):
            lines.append(f"- {meaning}: {', '.join(tests[key][:20])}" + (f" and {len(tests[key]) - 20} more" if len(tests[key]) > 20 else ""))
    return "\n".join(lines)


def shown_checks(history: Sequence[Mapping[str, Any]] | None) -> dict[str, Any] | None:
    """What the server found about an item's files as they are; None when they changed since, or it never looked."""
    for entry in reversed(history or []):
        if entry.get("kind") == CHECKS:
            return entry.get("checks")
        if entry.get("kind") in ("work", "merged"):
            return None
    return None


def unchecked(why: str, agents_ran: str | None = None) -> dict[str, Any]:
    """What a card shows when the server did not run the tests: the reason, unless an agent ran them."""
    return {"tests": {"state": agents_ran} if agents_ran else not_run(why)}
