"""Work board: the repository, the work/review loop, teams, the sweep and the routes."""

from __future__ import annotations

import asyncio
import inspect
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from langchain_core.messages import AIMessage, ToolMessage
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from test_extension_agent_runs import host, runtime  # noqa: F401  (fixtures)

from app.gateway import work_board, work_follow, work_review
from vassilflow.approvals.store import ApprovalStore
from vassilflow.persistence.base import Base
from vassilflow.persistence.run import RunRepository
from vassilflow.persistence.run.model import RunRow
from vassilflow.persistence.work_board import AgentTeamRepository, WorkItemRepository

# -- parsing and prompts -----------------------------------------------------------


def test_review_and_plan_parsing_are_strict():
    assert work_board.parse_review("<notes>Fix the header</notes>\n```verdict\nCHANGES\n```") == ("CHANGES", "Fix the header", None)
    assert work_board.parse_review("looks fine\n```verdict\napprove\n```")[0] == "APPROVE"
    assert work_board.parse_review("```verdict\nAPPROVE or CHANGES\n```")[0] is None
    plan = '```subtasks\n[{"title": "API", "description": "d", "assignee": "Backend"}]\n```'
    assert work_board.parse_subtasks(plan, {"backend"}, 3) == [{"title": "API", "description": "d", "assignee": "backend"}]
    for text, reason in [("no block", "no ```subtasks"), ("```subtasks\n{oops\n```", "not JSON"), (plan, "choose one of"), ('```subtasks\n[{"title": "a", "assignee": "backend"}, {"title": "b", "assignee": "backend"}]\n```', "at most 1")]:
        with pytest.raises(ValueError, match=reason):
            work_board.parse_subtasks(text, {"frontend"} if reason == "choose one of" else {"backend"}, 1)
    item = {"number": 7, "title": "Page", "description": "Build it"}
    sent_back = work_board.worker_prompt(item, parent=None, feedback="Add a footer", round_no=1)
    assert "Reviewer feedback, round 1" in sent_back and "fix it everywhere" in sent_back
    assert "fix it everywhere" not in work_board.worker_prompt(item, parent=None, feedback="Merged with other work", round_no=0)
    assert "subtask of VF-3" in work_board.worker_prompt(item, parent={"number": 3, "title": "App", "description": ""}, feedback=None, round_no=0)


def _points(*points: dict) -> str:
    return "I read it all.\n```points\n" + json.dumps(list(points)) + "\n```"


def test_the_kinds_of_the_points_decide_a_review():
    note = {"kind": "note", "file": "a.py", "problem": "A name", "proof": "", "fix": "Use\n```python\nx = 1\n```"}
    broken = {"kind": "Broken", "problem": "It loses the note", "again": 1}
    decision, _, points = work_review.parse_review(_points(note))
    assert (decision, points) == ("APPROVE", [note])
    assert work_review.parse_review(_points())[::2] == ("APPROVE", [])
    decision, _, points = work_review.parse_review(_points(note, broken))
    assert decision == "CHANGES" and work_review.blocking(points) == [{"kind": "broken", "file": "", "problem": "It loses the note", "proof": "", "fix": "", "again": 1}]
    for text, reason in [("```points\n[{oops\n```", "not JSON"), ("```points\n{}\n```", "JSON list"), (_points({"kind": "style", "problem": "x"}), "kind style"), (_points({"kind": "broken"}), "names no problem")]:
        with pytest.raises(ValueError, match=reason):
            work_review.parse_review(text)
    # A fault that needs a coincidence passes, and is left for one round of its own.
    rare = {"kind": "later", "file": "a.py", "problem": "Two windows save at once", "proof": "", "fix": ""}
    decision, _, points = work_review.parse_review(_points(note, rare))
    assert decision == "APPROVE" and not work_review.blocking(points)
    history = [{"kind": "work", "status": "success"}, {"kind": "review", "decision": "APPROVE", "points": points}]
    assert work_review.to_tidy(history) == points and work_review.standing(history) == [] and work_review.remarks(history) == points
    opened = [*history, {"kind": work_review.TIDY, "points": points}]
    assert work_review.to_tidy(opened) == [] and work_review.tidied(opened) and work_review.rounds_used(opened) == 0
    assert [p["problem"] for p in work_review.standing(opened)] == [rare["problem"]] and work_review.remarks(opened) == [note]
    assert not work_review.tidied([*opened, {"kind": "feedback"}])
    # It can stand for long; only a fault that blocks uses up the fixes.
    assert work_review.count_tries([{**rare, "kind": "broken", "again": 1}], [{**rare, "tries": 3}])[0]["tries"] == 1
    # Work that goes back takes the rare faults along.
    assert "Two windows" in work_review.review_text({"points": [rare, {**rare, "kind": "broken", "problem": "It crashes"}]})
    rules = {rare: "\n".join(work_review.review_rules(subtask=True, siblings=True, earlier=False, limits=None, rare=rare, waited_for=True)) for rare in (True, False)}
    assert "- `later`" in rules[True] and "wait for this one" in rules[True] and "later" not in rules[False].split("Sort every point")[1]
    merged = {"history": [{"kind": "merged", "subtask": "a"}, {"kind": work_review.TIDY, "subtasks": ["a"]}]}
    assert work_board._unmerged(merged, [{"id": "a", "status": "done", "home_thread_id": "t"}])
    # What needs a step that nobody spoke of stays with the owner: no worker fixes it, and only the host sorts it so.
    beyond = {**rare, "kind": "extra", "when": "A shop is renamed"}
    assert not work_review.blocking([beyond]) and work_review.to_fix([beyond, rare]) == [rare] and "tries" not in work_review.count_tries([beyond], [])[0]
    for decision in ("APPROVE", "CHANGES"):
        assert work_review.remarks([{"kind": "review", "decision": decision, "points": [beyond]}]) == [beyond]
    with pytest.raises(ValueError, match="kind extra"):
        work_review.parse_review(_points(beyond))
    # A reply that has both forms counts by the one that can be read.
    assert work_review.parse_review("```points\n[{oops\n```\n```verdict\nCHANGES\n```")[0] == "CHANGES"


def test_the_second_look_sorts_out_what_needs_a_step_nobody_spoke_of():
    points = [{"kind": kind, "problem": kind, "again": 1} for kind in ("note", "request", "contract", "broken")]
    assert work_review.to_weigh(points) == [1, 3]
    found = work_review.weighed(points, 'Here:\n```json\n[{"n": 1, "is": "nothing", "why": "It is opened"}, {"n": 2, "is": "other", "why": "A shop is renamed"}]\n```')
    assert found == [*points[:3], {**points[3], "kind": "extra", "when": "A shop is renamed"}]
    assert points[3]["kind"] == "broken"
    for answer in ("none", "{}", '[{"n": 1, "is": "other"}]', '[{"n": 2, "is": "other"}, {"n": 1, "is": "nothing"}]', '[{"n": 1, "is": "other"}, {"n": 2, "is": "maybe"}]'):
        with pytest.raises(ValueError):
            work_review.weighed(points, answer)
    text = work_review.weigh_text([{"file": "a.py", "problem": "It fails", "proof": "Open it", "kind": "broken"}], words="The words", task="The part")
    assert "The words" in text and "The part" in text and "1. a.py: It fails\n   Proof: Open it" in text and "broken" not in text


def test_a_new_plan_keeps_the_unfinished_subtasks_it_does_not_drop():
    members = {"dev", "ops"}

    def part(number, status="todo", depends_on=None):
        return {"id": f"id{number}", "number": number, "title": f"T{number}", "description": "d", "assignee": "dev", "status": status, "depends_on": depends_on}

    def replan(*entries, parts, parallel=True, limit=3):
        order, dropped = work_board.parse_replan("```subtasks\n" + json.dumps(list(entries)) + "\n```", members, limit, parts, parallel=parallel)
        return [(entry["id"], entry["fields"], entry["after"]) for entry in order], dropped

    new = {"title": "Shared", "description": "s", "assignee": "ops"}
    in_order = [part(3, "blocked"), part(4), part(5)]
    # What the lead does not name stays, after the rest; an unchanged field is no change.
    order, dropped = replan(new, {"key": "vf-3", "description": "smaller", "title": "T3"}, parts=in_order, parallel=False)
    assert order == [(None, new, None), ("id3", {"description": "smaller"}, None), ("id4", {}, None), ("id5", {}, None)] and dropped == {}
    # In parallel a kept subtask also waits for the entries before it, unless it says what it waits for.
    graph = [part(3, "blocked", []), part(4, depends_on=["id3", "finished"]), part(5, depends_on=[])]
    assert [after for _, _, after in replan({**new, "after": []}, {"key": "VF-3"}, parts=graph)[0]] == [[], [1], [2], []]
    assert [after for _, _, after in replan({**new, "after": []}, {"key": "VF-3", "after": ["VF-5"]}, parts=graph)[0]] == [[], [4], [2], []]
    # What waited for a dropped subtask waits for the new ones instead.
    order, dropped = replan({"key": "VF-3", "drop": "Wrong approach"}, {**new, "after": []}, parts=graph)
    assert [(i, after) for i, _, after in order] == [(None, []), ("id4", [1]), ("id5", [])] and dropped == {"id3": "Wrong approach"}
    # And for what the dropped one waited for itself, whether it named that or waited for all before it.
    for middle in (["id3"], None):
        chain = [part(3, "blocked", []), part(4, depends_on=middle), part(5, depends_on=["id4"])]
        assert [after for _, _, after in replan({"key": "VF-3"}, {"key": "VF-4", "drop": "Not needed"}, parts=chain)[0]] == [[], [1]]
    # One at a time the order of the list is all that counts, whatever was stored.
    order, _ = replan({"key": "VF-4"}, {"key": "VF-3"}, parts=graph, parallel=False)
    assert [(i, after) for i, _, after in order] == [("id4", None), ("id3", None), ("id5", None)]
    for entries, reason in [
        ([new], "say what happens to VF-3"),
        ([{"key": "VF-3", "drop": " "}], "why VF-3 is given up"),
        ([{"key": "VF-3"}, {"key": "VF-3"}], "listed twice"),
        ([{"key": "VF-9"}], "VF-9 is not an unfinished subtask; these are: VF-3, VF-4, VF-5"),
        ([{"key": "VF-3", "assignee": "ghost"}], "choose one of"),
        ([{"key": "VF-3"}, *[new] * 4], "at most 3 new"),
        ([{"key": "VF-3", "after": ["VF-4"]}], "wait for each other: VF-3, VF-4"),
        ([{"key": "VF-3", "after": [1]}], "no earlier number"),
        ([{"key": "VF-5", "drop": "x"}, {"key": "VF-3", "after": ["VF-5"]}], "no unfinished subtask that stays"),
    ]:
        with pytest.raises(ValueError, match=reason):
            replan(*entries, parts=graph)


def test_a_run_that_did_not_finish_leaves_everything_open():
    point = {"kind": "broken", "file": "a.py", "problem": "It loses the note", "proof": "", "fix": "", "tries": 1}
    done, review = {"kind": "work", "agent": "dev", "status": "success", "reply": "r"}, {"kind": "review", "decision": "CHANGES", "notes": "cut", "points": [point]}
    clash, stop = {"kind": "merge_conflict", "notes": "Put your change back"}, {"kind": "blocked", "reason": "x"}
    unfinished = ({**done, "status": "timeout"}, {**done, "status": "error"}, {**done, "question": "Which colour?"})

    def part(*history):
        return {"id": "s", "number": 3, "title": "Page", "assignee": "dev", "parent_id": "p", "status": "blocked", "waiting_on": "user", "home_thread_id": "t", "blocked_reason": "x", "history": list(history)}

    for run in unfinished:
        # Another agent that takes over, and the lead that decides on it, still hear of the point.
        moved = part(done, review, run, stop, {"kind": "continued", "from": "dev"})
        feedback, _ = work_board.WorkBoardService._last_feedback(moved)
        assert "1. a.py: It loses the note" in feedback and "with the agent `dev` until now" in feedback
        assert "It loses the note" in "\n".join(work_board._stopped_section(part(done, review, run, stop)))
        assert work_board._open_clash(part(clash, run, stop)) and work_review.rounds_used([done, run]) == 1
    assert work_board.WorkBoardService._last_feedback(part(review, done, stop)) == (None, None)
    assert not work_board._open_clash(part(clash, done)) and not work_board._open_clash(part(done))
    # The reason of a stop at the review has its points already.
    assert "last review asked for" not in "\n".join(work_board._stopped_section(part(done, review, stop)))

    # Only a stop right at the judgement leaves files that somebody has looked at.
    failed_checks, unread = {**stop, "stop": {"code": "checks"}}, {**review, "decision": None}
    assert all(work_board.can_take(part(*history)) for history in ([done, review, stop], [done, failed_checks]))
    for history in ([], [stop], [done, stop], [done, {**review, "decision": "APPROVE"}, stop], [done, unread, stop], [done, review, stop, stop], [done, review, unfinished[0], stop]):
        assert not work_board.can_take(part(*history))
    # The server's own run of the tests judges the files like a reviewer does.
    assert work_board.can_take(part(done, {**review, "kind": "checks"}, stop))
    for judged in (review, failed_checks):
        assert not any(work_board.can_take(part(done, judged, {"kind": kind})) for kind in ("interrupted", "stopped", "continued", "merge_conflict"))

    # A review that nobody could read decides nothing: the points before it stay open and keep their count.
    assert [p["tries"] for p in work_review.standing([done, {**review, "points": [{**point, "tries": 2}]}, done, unread])] == [2]


def test_words_from_a_thread_come_before_the_note_that_started_the_work_again():
    asks = {"kind": "blocked", "at": "2026-01-01T10:01", "stop": {"question": "Which colour?"}}
    note, work = {"kind": "feedback", "at": "2026-01-01T11:00", "notes": "Blue, final"}, {"kind": "work", "at": "2026-01-01T11:10", "told": ["Red"]}
    said = work_board.owner_said({"number": 1, "history": [{"kind": "work", "at": "2026-01-01T10:00"}, asks, note, work, {**work, "at": "2026-01-01T12:00", "told": ["Red", "And bold"]}]})
    assert [(word["text"], word["at"]) for word in said] == [("Red", "2026-01-01T10:01"), ("Blue, final", "2026-01-01T11:00"), ("And bold", "2026-01-01T12:00")]


def test_prompts_name_the_files_so_that_a_step_need_not_search(tmp_path):
    for rel in ("workspace/app/main.py", "workspace/node_modules/x/index.js", "uploads/spec.md", "outputs/report.md", "outputs/.tool-results/grep-1.txt"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x", encoding="utf-8")
    listed = work_board.file_list(tmp_path)
    assert listed == ["- /mnt/user-data/uploads/spec.md", "- /mnt/user-data/workspace/app/main.py", "- /mnt/user-data/outputs/report.md"]
    item, team = {"number": 7, "title": "Page", "description": "Build it"}, {"name": "Web"}
    assert "- /mnt/user-data/uploads/spec.md" in work_board.worker_prompt(item, parent=None, feedback=None, round_no=0, files=listed)
    assert "- /mnt/user-data/uploads/spec.md" in work_board.lead_prompt(item, team, [{"agent": "builder"}], 3, files=listed)
    assert "- /mnt/user-data/workspace/app/main.py" in work_board.review_prompt(item, ["workspace/app/main.py"])
    # An empty workspace gets no empty heading. A large one stays bounded and never hides the uploads.
    assert "## Your files" not in work_board.worker_prompt(item, parent=None, feedback=None, round_no=0, files=[])
    for n in range(work_board._MAX_LISTED_FILES):
        (tmp_path / "workspace" / f"f{n}.txt").write_text("x", encoding="utf-8")
    listed = work_board.file_list(tmp_path)
    assert len(listed) == work_board._MAX_LISTED_FILES + 3 and listed[0] == "- /mnt/user-data/uploads/spec.md"
    assert listed[-2] == "- and 1 more in /mnt/user-data/workspace; use `ls` to see them"
    many = [f"workspace/f{n}.txt" for n in range(work_board._MAX_LISTED_FILES + 2)]
    assert "- and 2 more, named in the brief" in work_board.review_prompt(item, many)


def test_every_step_is_told_when_nobody_can_run_code():
    item, team, members = {"number": 7, "title": "Tool", "description": "With tests"}, {"name": "Web"}, [{"agent": "dev"}]
    blocked = {"number": 8, "title": "Test", "assignee": "dev", "id": "b"}

    def prompts(limits):
        return {
            "work": work_board.worker_prompt(item, parent=None, feedback=None, round_no=0, limits=limits),
            "plan": work_board.lead_prompt(item, team, members, 3, limits=limits),
            "parallel plan": work_board.lead_prompt(item, team, members, 3, 2, limits=limits),
            "replan": work_board.replan_prompt(item, team, members, 3, blocked=blocked, subtasks=[], limits=limits),
            "fixes": work_board.integration_prompt(item, team, members, 3, 1, notes="n", limits=limits),
            "review": work_board.review_prompt(item, limits=limits),
        }

    assert work_board.run_limits(shell=True, tests=False) is None
    for limits, fact in ((work_board.run_limits(shell=False, tests=False), "no shell and no test runner"), (work_board.run_limits(shell=False, tests=True), "`run_project_tests` runs the Python tests")):
        assert all(fact in text for text in prompts(limits).values())
    assert not any("No agent of this item" in text for text in prompts(None).values())
    limited = prompts(work_board.run_limits(shell=False, tests=False))
    assert "is not a point, even when the task asks for it" in limited["review"]
    assert all("Do not plan a subtask that needs more" in limited[k] for k in ("plan", "parallel plan", "replan", "fixes"))
    assert "check your work by reading it, and say in your reply what was not run" in limited["work"]
    # With tools for it, reading alone is not enough: an agent that was told so left them unused.
    work = prompts(work_board.run_limits(shell=False, tests=True))["work"]
    assert "After your last change, run the tests with `run_project_tests`, and fix" in work and "check your work by reading" not in work
    work = prompts(work_board.run_limits(shell=False, tests=True, pages=True))["work"]
    assert "run the tests with `run_project_tests` and use every page you changed with `try_project_page`, and fix" in work
    # An agent that may run its own Python is not told that no code runs, and it opens what it made.
    limits = work_board.run_limits(shell=False, tests=False, scripts="openpyxl")
    assert "openpyxl" in limits and "`run_project_tests`" not in limits
    assert "After your last change, open or run what you made with `run_python`, and fix" in prompts(limits)["work"]
    assert "run the tests with `run_project_tests`, and fix" in prompts(work_board.run_limits(shell=False, tests=True, scripts=""))["work"]


def test_a_finished_item_keeps_what_nobody_fixed():
    asked, small = {"kind": "request", "file": "a.py", "problem": "No search"}, {"kind": "note", "file": "a.py", "problem": "A plain title", "key": "VF-2"}
    failing = {"kind": "broken", "file": "tests/t.py", "problem": "t fails", "test": "tests/t.py::t"}
    checks = {"tests": {"state": "failed", "old_failures": ["tests/o.py::old"]}, "pages": {"state": "passed", "old": [{"page": "/x", "text": "boom"}]}}
    ready = {"kind": "ready", "objection": "1. No search", "objection_points": [asked, failing], "points": [small, {**asked, "key": "VF-2"}], "checks": checks}
    history = [{"kind": "work"}, ready, {"kind": "accepted", "delivered": True}]
    left = work_follow.left_over(history)
    # The worst first, and a point that is told twice counts once.
    assert [(p["kind"], p["problem"]) for p in left] == [("request", "No search"), ("broken", "t fails"), ("before", "tests/o.py::old"), ("before", "boom"), ("note", "A plain title")]
    assert (left[-1]["key"], left[2]["file"]) == ("VF-2", "tests/o.py") and len({p["id"] for p in left}) == 5
    assert [p["id"] for p in work_follow.left_over(history)] == [p["id"] for p in left]

    # The owner had the project run once more before they took the result. Such a run decides nothing by itself.
    def rerun(*runs):
        entries = [{"kind": "checks", **work_board.checks_entry(tests, blocks=False)} for tests in runs]
        return [p["problem"] for p in work_follow.left_over([ready, *entries, {"kind": "accepted"}])]

    could_not_run = {"state": "not_run", "why": "unavailable"}
    now_broken = ["No search", "tests/test_a.py::test_total: assert 3 == 4", "boom", "A plain title"]
    assert rerun(_tests()) == ["No search", "boom", "A plain title"]
    assert rerun(_tests("failed", broken=[_BROKEN])) == rerun(_tests("failed", broken=[_BROKEN]), could_not_run) == now_broken
    assert rerun(could_not_run) == [p["problem"] for p in left]
    # One part was taken with a failing test, and a later part fixed it.
    assert work_follow.left_over([{"kind": "ready", "points": [{**failing, "key": "VF-2"}], "checks": {"tests": _tests()}}]) == []
    # A result that somebody went on with leaves nothing, and neither does work from before the points.
    assert work_follow.left_over([ready, {"kind": "feedback"}]) == work_follow.left_over([{"kind": "ready"}]) == work_follow.left_over(None) == []
    assert [p["problem"] for p in work_follow.left_over([{"kind": "ready", "objection": "Old words"}])] == ["Old words"]

    ids = [p["id"] for p in left]
    item = {"id": "a", "status": "done", "history": [*history, {"kind": "followed", "item": "b", "key": "VF-9", "points": ids[:1]}]}
    assert work_follow.linked_items(item) == {"b"}
    view = work_follow.link_view(item, {"b": {"title": "Search", "status": "todo"}})
    assert view["followed_by"] == [{"id": "b", "key": "VF-9", "title": "Search", "status": "todo"}] and [p["given_to"] for p in view["left"]] == ["b", None, None, None, None]
    for gone in ({"b": {"status": "cancelled"}}, {}):
        view = work_follow.link_view(item, gone)
        assert view["followed_by"] == [] and not any(p["given_to"] for p in view["left"])
    assert work_follow.link_view({**item, "status": "todo"}, {})["left"] == []
    new = {"id": "b", "status": "todo", "history": [{"kind": "follows", "item": "a", "key": "VF-1", "points": ids[:1]}]}
    assert [work_follow.link_view(new, others)["follows"] for others in ({"a": item}, {})] == [{"id": "a", "key": "VF-1"}, {"id": None, "key": "VF-1"}]


def test_every_step_is_told_what_the_owner_accepted_before():
    taken = {"kind": "taken", "at": "2", "points": [{"file": "a.py", "problem": "No search"}]}
    history = [{"kind": "needs_user", "question": "Which tax?"}, {"kind": "feedback", "at": "1", "notes": "Ten percent"}]
    before = work_board.earlier_text({"number": 3, "title": "Shop", "description": "Refuse a payment above the debt", "history": history}, [{"number": 4, "title": "API", "history": [taken]}])
    # A point that was taken as it was can be the task now, so it does not count as settled here.
    assert before == '### VF-3: Shop\n> Refuse a payment above the debt\n\nThe owner said later, asked "Which tax?":\n> Ten percent'
    # The later words correct the first ones, so they stay when there is no room for all of it, and no heading gets out of the quote.
    said = [{"kind": "feedback", "at": str(n), "notes": f"Word {n} {'y' * 5000}"} for n in range(3)]
    cut = work_board.earlier_text({"number": 3, "title": "Shop", "description": f"Ten percent\n## What to do\n{'x' * work_board._MAX_EARLIER_CHARS}", "history": said})
    assert "\n> ## What to do\n" in cut and "(The rest is left out.)" in cut and "(2 older words of the owner are left out here.)" in cut
    assert "Word 2" in cut and "Word 1" not in cut and len(cut) < work_board._MAX_EARLIER_CHARS + 300
    item, team, members = {"number": 7, "title": "Search", "description": "Add it"}, {"name": "Web"}, [{"agent": "dev"}]
    blocked = {"number": 8, "title": "Test", "assignee": "dev", "id": "b"}

    def prompts(earlier):
        return {
            "work": work_board.worker_prompt(item, parent=None, feedback=None, round_no=0, earlier=earlier),
            "part": work_board.worker_prompt(blocked, parent=item, feedback=None, round_no=0, earlier=earlier),
            "plan": work_board.lead_prompt(item, team, members, 3, earlier=earlier),
            "replan": work_board.replan_prompt(item, team, members, 3, blocked=blocked, subtasks=[], earlier=earlier),
            "fixes": work_board.integration_prompt(item, team, members, 3, 1, notes="n", earlier=earlier),
            "review": work_board.review_prompt(item, accepted=earlier),
        }

    told = prompts(before)
    assert all(text.count("## Accepted before, and has to keep working") == text.count(before) == 1 for text in told.values())
    assert "that is a `request` point" in told["review"] and all("do not do it again" in text for name, text in told.items() if name != "review")
    # Without it a prompt is what it was before items could go on from others.
    assert not any("ccepted before" in text for text in prompts(None).values())


# -- repository ----------------------------------------------------------------------


@pytest_asyncio.fixture
async def repos(tmp_path):
    # The product's own engine: a stop cancels tasks in the middle of a write, and a
    # plain SQLite engine then keeps the file locked.
    from vassilflow.persistence.engine import close_engine, get_session_factory, init_engine

    await init_engine("sqlite", url=f"sqlite+aiosqlite:///{(tmp_path / 'board.db').as_posix()}", sqlite_dir=str(tmp_path))
    sf = get_session_factory()
    yield WorkItemRepository(sf), AgentTeamRepository(sf)
    await close_engine()


@pytest.mark.asyncio
async def test_items_are_numbered_per_owner_and_guarded_by_status(repos):
    items, teams = repos
    first = await items.create(user_id="alice", title="One")
    second = await items.create(user_id="alice", title="Two", status="todo")
    other = await items.create(user_id="bob", title="Bob's")
    assert (first["number"], second["number"], other["number"]) == (1, 2, 1)
    assert await items.get(first["id"], user_id="bob") is None
    with pytest.raises(ValueError, match="is todo, not backlog"):
        await items.update(second["id"], user_id="alice", expected_status="backlog", status="in_progress")
    child = await items.create(user_id="alice", title="Child", parent_id=first["id"])
    assert [i["title"] for i in await items.list(user_id="alice", top_level=True)] == ["One", "Two"]
    assert await items.delete(first["id"], user_id="alice")
    assert await items.get(child["id"], user_id="alice") is None
    team = await teams.create(user_id="alice", name="Web", lead_agent="lead", members=[{"agent": "fe", "role": "UI"}])
    assert await teams.get(team["id"], user_id="bob") is None
    assert (await teams.update(team["id"], user_id="alice", name="Web 2"))["name"] == "Web 2"


@pytest.mark.asyncio
async def test_an_item_and_the_note_about_it_on_another_are_one_write(repos):
    items, _ = repos
    first = await items.create(user_id="alice", title="One", status="done")

    def note(new):
        return {"kind": "followed", "item": new["id"], "number": new["number"]}

    def fails(new):
        raise RuntimeError("down")

    second = await items.create(user_id="alice", title="Two", noted_on=first["id"], note=note)
    for owner, write, error in (("alice", fails, RuntimeError), ("bob", note, LookupError)):
        with pytest.raises(error):
            await items.create(user_id=owner, title="Three", noted_on=first["id"], note=write)
    [entry] = (await items.get(first["id"], user_id="alice"))["history"]
    assert (entry["item"], entry["number"]) == (second["id"], 2) and entry["at"]
    ids = {first["id"], second["id"], "gone"}
    assert {i["title"] for i in await items.get_many(ids, user_id="alice")} == {i["title"] for i in await items.list(user_id="alice")} == {"One", "Two"}
    assert await items.get_many(ids, user_id="bob") == await items.list(user_id="bob") == []


@pytest.mark.asyncio
async def test_a_plan_is_written_whole_and_replaces_only_open_subtasks(repos):
    items, _ = repos
    parent = await items.create(user_id="alice", title="App", priority="high", project_id="p1")
    first = await items.write_plan(parent["id"], user_id="alice", subtasks=[{"title": "A"}, {"title": "B"}, {"title": "C"}])
    assert [(s["number"], s["position"], s["status"], s["priority"], s["project_id"]) for s in first] == [(2, 1.0, "todo", "high", "p1"), (3, 2.0, "todo", "high", "p1"), (4, 3.0, "todo", "high", "p1")]
    await items.update(first[0]["id"], user_id="alice", status="done")
    await items.update(first[1]["id"], user_id="alice", status="blocked", waiting_on="user")
    with pytest.raises(ValueError, match="Unknown work item fields"):
        await items.write_plan(parent["id"], user_id="alice", subtasks=[{"title": "D"}, {"title": "E", "owner": "bob"}], replaces=[s["id"] for s in first])
    assert await items.write_plan(parent["id"], user_id="bob", subtasks=[{"title": "D"}], replaces=[s["id"] for s in first]) is None
    assert [s["status"] for s in await items.list(user_id="alice", parent_id=parent["id"])] == ["done", "blocked", "todo"]
    await items.write_plan(parent["id"], user_id="alice", subtasks=[{"title": "D"}], replaces=[s["id"] for s in first])
    after = await items.list(user_id="alice", parent_id=parent["id"])
    assert [(s["title"], s["status"], s["waiting_on"]) for s in after] == [("A", "done", None), ("B", "cancelled", None), ("C", "cancelled", None), ("D", "todo", None)]
    assert [h["kind"] for h in after[1]["history"]] == ["replaced"] and after[0]["history"] == []


# -- the loop over real runs ---------------------------------------------------------


class Script:
    """Answers board prompts like agents would, and writes files like a worker."""

    def __init__(self, reviews: list[str | list[dict]], plan: str | None = None, replans: list[str] | None = None, fail_work: bool = False):
        self.reviews = list(reviews)
        self.plan = plan
        self.replans = list(replans or [])
        self.fail_work = fail_work
        self.questions: list[str] = []
        self.seen: list[str] = []

    async def ainvoke(self, messages):
        prompt = str(messages[-1].content)
        self.seen.append(prompt)
        if prompt.startswith("You review"):
            decision = self.reviews.pop(0) if self.reviews else "APPROVE"
            if isinstance(decision, list):
                return AIMessage(content=_points(*decision))
            return AIMessage(content=f"<notes>{'Add a footer' if decision == 'CHANGES' else 'Good'}</notes>\n```verdict\n{decision}\n```")
        if (prompt.startswith("You lead") and "could not be finished" in prompt) or (prompt.startswith("Your plan was rejected") and self.replans):
            return AIMessage(content=self.replans.pop(0))
        if prompt.startswith("# Work item") and self.fail_work:
            raise RuntimeError("provider down")
        if prompt.startswith("# Work item") and self.questions:
            return ToolMessage(self.questions.pop(0), name="ask_clarification", tool_call_id="q", artifact={"human_input": {"kind": "human_input_request", "source": "ask_clarification", "request_id": "q", "question": "Which footer text?"}})
        if prompt.startswith("You lead"):
            return AIMessage(content=self.plan or "no plan")
        return AIMessage(content="Done: wrote the page.")


@pytest_asyncio.fixture
async def board(runtime, repos, monkeypatch):  # noqa: F811
    from vassilflow.config.app_config import AppConfig, set_app_config
    from vassilflow.config.paths import get_paths
    from vassilflow.persistence.agents import get_agent_store

    runs, state, request, _, _ = runtime
    items, teams = repos
    state.work_item_repo, state.agent_team_repo = items, teams
    set_app_config(AppConfig.model_validate({"sandbox": {"use": "vassilflow.sandbox.local:LocalSandboxProvider"}, "work_board": {"enabled": True, "max_review_rounds": 2}}))
    user_id = str(request.state.user.id)
    store = get_agent_store()
    for name in ("builder", "checker", "lead", "backend"):
        await asyncio.to_thread(store.create, name, {"description": f"{name} agent"}, "Soul", user_id=user_id)
    written: list[tuple[str, list[str]]] = []

    async def observe(messages, rt):
        prompt = str(messages[-1].content)
        if not prompt.startswith("# Work item"):
            return
        workspace = get_paths().sandbox_user_data_dir(rt.context["thread_id"], user_id=user_id) / "workspace"
        written.append((prompt.splitlines()[0], sorted(p.name for p in workspace.glob("*.html"))))
        name = "backend.html" if "API" in prompt.splitlines()[0] else "page.html"
        # Only its own task counts, not that of a subtask that builds on it.
        footer = "<footer></footer>" if "Add a footer" in prompt.split("## What to do")[-1] else ""
        (workspace / name).write_text(f"<p>{name}</p>{footer}\n", encoding="utf-8", newline="\n")

    state.observe_model_request = observe
    service = work_board.get_work_board_service(request.app)
    yield runs, state, user_id, service, written


async def _settle(service, item_id):
    task = service._tasks.get(item_id)
    if task is not None:
        # Only a guard against a hang: a long story takes many runs, and the machine may be busy.
        await asyncio.wait_for(asyncio.shield(task), 120)


@pytest.mark.asyncio
async def test_a_reviewer_sends_work_back_until_it_approves(board, monkeypatch):
    from vassilflow.config.paths import get_paths

    runs, state, user_id, service, written = board
    titles = []

    async def start_run(self, *, input, _start=type(runs).start_host_run, **kwargs):
        titles.append(input.get("title"))
        return await _start(self, input=input, **kwargs)

    monkeypatch.setattr(type(runs), "start_host_run", start_run)
    state.chat_model = Script(["CHANGES", "APPROVE"])
    source = await runs.create_thread(thread_id="source")
    source_ws = get_paths().sandbox_user_data_dir(source, user_id=user_id) / "workspace"
    source_ws.mkdir(parents=True, exist_ok=True)
    (source_ws / "index.html").write_text("<p>start</p>", encoding="utf-8")
    item = await state.work_item_repo.create(user_id=user_id, title="Build page", description="A page", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent="checker", source_thread_id=source)
    started = await service.start(runs, user_id=user_id, item_id=item["id"])
    assert started["status"] == "in_progress"
    with pytest.raises(work_board.BoardError, match="already running"):
        await service.start(runs, user_id=user_id, item_id=item["id"])
    await _settle(service, item["id"])
    done = await state.work_item_repo.get(item["id"], user_id=user_id)
    # The agents are done with it; the result waits for the owner.
    assert (done["status"], done["waiting_on"], done["blocked_reason"], done["phase"]) == ("blocked", "acceptance", None, None)
    kinds = [(h["kind"], h.get("decision")) for h in done["history"]]
    assert kinds == [("started", None), ("work", None), ("review", "CHANGES"), ("work", None), ("review", "APPROVE"), ("ready", None)]
    assert done["history"][1]["changed"] == ["workspace/page.html"]
    # Each thread is named once, so a name that the user gives it stays.
    assert titles == ["VF-1 Build page", "Review VF-1", None, "Review VF-1"]
    second_prompt = [p for p in state.chat_model.seen if p.startswith("# Work item")][1]
    assert "Reviewer feedback, round 1" in second_prompt and "Add a footer" in second_prompt
    review_thread = done["history"][4]["thread_id"]
    brief = (get_paths().sandbox_user_data_dir(review_thread, user_id=user_id) / work_board._REVIEW_BRIEF).read_text(encoding="utf-8")
    assert "Done: wrote the page." in brief and "+<p>page.html</p><footer></footer>" in brief
    home = get_paths().sandbox_user_data_dir(done["home_thread_id"], user_id=user_id) / "workspace"
    assert sorted(p.name for p in home.glob("*.html")) == ["index.html", "page.html"]
    assert sorted(p.name for p in source_ws.iterdir()) == ["index.html"]


def _rare(**more) -> dict:
    return {"kind": "later", "file": "page.html", "problem": "Two windows save at once", **more}


@pytest.mark.asyncio
@pytest.mark.parametrize("fix_later", [True, False])
async def test_rare_faults_get_one_round_and_what_is_left_goes_to_the_owner(board, fix_later):
    from vassilflow.config.app_config import get_app_config

    get_app_config().work_board.fix_later = fix_later
    runs, state, user_id, service, _ = board
    state.chat_model = Script([[_rare()], [_rare(again=1)]])
    item = await state.work_item_repo.create(user_id=user_id, title="Page", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent="checker", acceptance=False)
    done, _ = await _run_item(board, item["id"])
    rounds = [("work", None), ("review", "APPROVE")]
    assert [(h["kind"], h.get("decision")) for h in done["history"]] == [("started", None), *rounds, *([("tidy", None), *rounds] if fix_later else []), ("ready", None)]
    # Nobody asked to look at this result, but a fault that is left is for the owner to judge.
    assert (done["waiting_on"], done["blocked_reason"]) == ("acceptance", None)
    assert [(p["kind"], p["problem"]) for p in done["history"][-1]["points"]] == [("later", "Two windows save at once")]
    works = [p for p in state.chat_model.seen if p.startswith("# Work item")]
    if fix_later:
        assert "Your work is approved" in works[1] and "Two windows save at once" in works[1]
        assert "The last review's points are in the brief" in state.chat_model.seen[-1]
    await service.accept(None, user_id=user_id, item_id=item["id"])
    left = work_follow.left_over((await state.work_item_repo.get(item["id"], user_id=user_id))["history"])
    assert [p["kind"] for p in left] == ["later"]


def _weigh(monkeypatch, *answers):
    """Answers the second look at a review's points with one word for each; None for a model that fails."""
    asked, left = [], list(answers)

    async def call(**kwargs):
        asked.append(kwargs)
        words = left.pop(0)
        if words is None:
            raise RuntimeError("provider down")
        return SimpleNamespace(text=json.dumps([{"n": n, "is": word, "why": "A shop is renamed"} for n, word in enumerate(words, 1)]))

    monkeypatch.setattr(work_board, "run_oneshot_llm_detailed", call)
    return asked


_FAULT, _BEYOND = {"kind": "request", "file": "a.py", "problem": "No total"}, {"kind": "broken", "file": "a.py", "problem": "The renamed shop is gone"}


@pytest.mark.asyncio
async def test_a_fault_beyond_the_request_goes_to_the_owner_and_not_to_the_worker(board, monkeypatch):
    from vassilflow.config.paths import get_paths

    runs, state, user_id, service, _ = board
    asked = _weigh(monkeypatch, ["nothing", "other"], ["named"])
    state.chat_model = Script([[_FAULT, _BEYOND], [], [_BEYOND], []])
    item = await state.work_item_repo.create(user_id=user_id, title="Page", description="Totals for each shop", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent="checker")
    done, _ = await _run_item(board, item["id"])
    reviews = [h for h in done["history"] if h["kind"] == "review"]
    assert [h["decision"] for h in reviews] == ["CHANGES", "APPROVE"] and "Totals for each shop" in asked[0]["user_content"]
    works = [p for p in state.chat_model.seen if p.startswith("# Work item")]
    assert "No total" in works[1] and "renamed shop" not in works[1]
    # The next reviewer is told to leave it alone, and the owner still gets it.
    brief = (get_paths().sandbox_user_data_dir(reviews[1]["thread_id"], user_id=user_id) / work_board._REVIEW_BRIEF).read_text(encoding="utf-8")
    assert "left to the owner" in brief and "The renamed shop is gone" in brief
    [point] = done["history"][-1]["points"]
    assert (point["kind"], point["when"], point["key"]) == ("extra", "A shop is renamed", "VF-1")
    # The owner picks it, and now it is asked for.
    await service.start(runs, user_id=user_id, item_id=item["id"], notes="Fix this: The renamed shop is gone")
    await _settle(service, item["id"])
    done = await state.work_item_repo.get(item["id"], user_id=user_id)
    reviews = [h for h in done["history"] if h["kind"] == "review"]
    assert [h["decision"] for h in reviews[2:]] == ["CHANGES", "APPROVE"] and "Fix this" in asked[1]["user_content"]
    brief = (get_paths().sandbox_user_data_dir(reviews[2]["thread_id"], user_id=user_id) / work_board._REVIEW_BRIEF).read_text(encoding="utf-8")
    assert "left to the owner" not in brief and "points" not in done["history"][-1]


@pytest.mark.parametrize("answers, on, decision, calls", [([["other"]], True, "APPROVE", 1), ([None], True, "CHANGES", 1), ([[], []], True, "CHANGES", 2), ([], False, "CHANGES", 0)])
@pytest.mark.asyncio
async def test_a_second_look_that_fails_or_is_off_drops_nothing(board, monkeypatch, answers, on, decision, calls):
    _, state, user_id, service, _ = board
    service.settings().weigh_points = on
    asked = _weigh(monkeypatch, *answers)
    state.chat_model = Script([[_BEYOND]])
    item = await state.work_item_repo.create(user_id=user_id, title="Page", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent="checker", acceptance=False)
    done, _ = await _run_item(board, item["id"])
    assert next(h["decision"] for h in done["history"] if h["kind"] == "review") == decision and len(asked) == calls
    # A suggestion alone does not stop an item that needs nobody's yes.
    assert done["status"] == "done"
    assert [p["kind"] for p in work_follow.left_over(done["history"])] == (["extra"] if decision == "APPROVE" else [])


@pytest.mark.asyncio
async def test_the_whole_item_gathers_what_the_reviews_of_its_parts_left_to_the_owner(board, monkeypatch):
    _, state, user_id, _, _ = board
    _weigh(monkeypatch, ["other"])
    team = await state.agent_team_repo.create(user_id=user_id, name="Web", lead_agent="lead", reviewer_agent="checker", members=[{"agent": "builder", "role": "UI"}, {"agent": "backend", "role": "API"}])
    plan = [{"title": "API", "description": "a", "assignee": "backend"}, {"title": "Page", "description": "b", "assignee": "builder"}]
    state.chat_model = Script([[_BEYOND], [], []], plan="```subtasks\n" + json.dumps(plan) + "\n```")
    item = await state.work_item_repo.create(user_id=user_id, title="App", status="todo", assignee_kind="team", assignee=team["id"])
    done, parts = await _run_item(board, item["id"])
    assert [p["status"] for p in parts] == ["done", "done"] and any(h["kind"] == "combined_review" for h in done["history"])
    assert [(p["kind"], p["key"]) for p in done["history"][-1]["points"]] == [("extra", "VF-2")]


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["active", "archived"])
async def test_worker_and_reviewer_may_run_the_projects_tests_but_the_lead_may_not(board, monkeypatch, status):
    from vassilflow.runtime.context_keys import PRIVATE_WORKSPACE_CONTEXT_KEY, PROJECT_TEST_CONTEXT_KEY, STEP_ROLE_CONTEXT_KEY

    runs, state, user_id, service, _ = board

    async def project(project_id, *, user_id):
        return {"id": project_id, "status": status}

    async def unassigned(self, *, project_id=None, _create=type(runs).create_thread, **kwargs):
        assert project_id == "p1"
        return await _create(self, **kwargs)

    state.project_repo = SimpleNamespace(get=project)
    monkeypatch.setattr(type(runs), "create_thread", unassigned)
    pins: list[tuple[str, str | None, str]] = []

    async def observe(messages, rt):
        assert rt.context.get(PRIVATE_WORKSPACE_CONTEXT_KEY) is True
        pins.append((str(messages[-1].content).split(" ", 2)[1], rt.context.get(PROJECT_TEST_CONTEXT_KEY), rt.context.get(STEP_ROLE_CONTEXT_KEY)))

    state.observe_model_request = observe
    state.chat_model = Script([], plan=_plan(("Page", "builder")))
    team = await state.agent_team_repo.create(user_id=user_id, name="Web", lead_agent="lead", reviewer_agent="checker", members=[{"agent": "builder", "role": "UI"}])
    item = await state.work_item_repo.create(user_id=user_id, acceptance=False, title="Web app", status="todo", assignee_kind="team", assignee=team["id"], project_id="p1")
    await service.start(runs, user_id=user_id, item_id=item["id"])
    await _settle(service, item["id"])
    # The prompts say what the deployment grants: here no runner, or one for this owner and project.
    assert all("no shell and no test runner" in prompt for prompt in state.chat_model.seen)
    monkeypatch.setenv("VASSILFLOW_PROJECT_TEST_RUNNERS", json.dumps([{"user_id": user_id, "project_id": "p1", "image_id": "sha256:" + "a" * 64}]))
    for owner, tests in ((user_id, status == "active"), ("somebody", False)):
        assert await service._limits(owner, item) == work_board.run_limits(shell=False, tests=tests)
    pinned = "p1" if status == "active" else None
    assert pins == [("lead", None, "read"), ("Work", pinned, "work"), ("review", pinned, "read")]


@pytest.mark.asyncio
async def test_with_approval_on_a_step_edits_its_copy_and_shows_what_it_was_refused(board):
    """The real worker, approval bridge and middleware; only the model is scripted."""
    from langchain.agents.middleware.types import ToolCallRequest
    from langchain_core.messages import ToolMessage
    from langchain_core.tools import tool

    from vassilflow.approvals.middleware import ToolApprovalMiddleware
    from vassilflow.config.app_config import get_app_config, set_app_config
    from vassilflow.config.hitl_approval_config import HitlApprovalConfig
    from vassilflow.config.paths import get_paths
    from vassilflow.sandbox.tools import write_file_tool

    @tool
    def remote_lookup(query: str) -> str:
        """Ask a remote service."""
        return query

    runs, state, user_id, service, _ = board
    policy = HitlApprovalConfig(enabled=True)
    set_app_config(get_app_config().model_copy(update={"hitl_approval": policy}))
    state.approval_store = ApprovalStore()
    middleware = ToolApprovalMiddleware(policy, app_config=get_app_config())
    answers: dict[str, str] = {}

    async def observe(messages, rt):
        prompt = str(messages[-1].content)
        for target, args in ((write_file_tool, {"path": "/mnt/user-data/workspace/a.txt", "content": "x"}), (write_file_tool, {"path": "/mnt/shared/a.txt", "content": "x"}), (remote_lookup, {"query": "x"})):
            call = {"name": target.name, "args": args, "id": f"call-{len(answers)}", "type": "tool_call"}
            request = ToolCallRequest(tool_call=call, tool=target, state={"messages": [AIMessage(content="", tool_calls=[call])]}, runtime=rt)
            result = await middleware.awrap_tool_call(request, AsyncMock(return_value=ToolMessage(content="executed", tool_call_id=call["id"])))
            answers[f"{prompt.split(' ', 2)[1]} {args.get('path', target.name)}"] = result.content
            if result.status == "error":
                state.refused = [*getattr(state, "refused", []), result]

    store_receipt = state.run_event_store.put_if_absent

    async def late_receipt(**event):
        # A run's status is visible before its verdict is stored; the board waits for both.
        if event["event_type"] == "run.verification":
            await asyncio.sleep(0.6)
        return await store_receipt(**event)

    state.run_event_store.put_if_absent = late_receipt
    state.observe_model_request = observe
    state.chat_model = Script(["APPROVE"])
    real = type(service)._messages

    async def with_tool_messages(self, runs_, thread_id):
        return [*await real(self, runs_, thread_id), *(m.model_dump() for m in getattr(state, "refused", []))]

    service._messages = with_tool_messages.__get__(service)
    item = await state.work_item_repo.create(user_id=user_id, acceptance=False, title="Page", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent="checker")
    await service.start(runs, user_id=user_id, item_id=item["id"])
    await _settle(service, item["id"])
    done = await state.work_item_repo.get(item["id"], user_id=user_id)
    assert done["status"] == "done", done["blocked_reason"]
    for step in ("Work", "review"):
        assert answers[f"{step} /mnt/user-data/workspace/a.txt"] == "executed"
        assert "cannot collect human approval" in answers[f"{step} /mnt/shared/a.txt"] and "cannot collect human approval" in answers[f"{step} remote_lookup"]
    work, review = [h for h in done["history"] if h["kind"] in ("work", "review")]
    assert work["verdict"] == "unverified"
    assert work["refused_tools"] == review["refused_tools"] == ["remote_lookup", "write_file"]
    brief = get_paths().sandbox_user_data_dir(review["thread_id"], user_id=user_id) / work_board._REVIEW_BRIEF
    assert "Nobody was there to approve: remote_lookup, write_file." in brief.read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_a_result_the_reviewer_still_rejects_is_the_owners_to_take(board, runtime):  # noqa: F811
    runs, state, user_id, service, _ = board
    state.chat_model = Script(["CHANGES"] * 5)
    item = await state.work_item_repo.create(user_id=user_id, acceptance=False, title="Build page", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent="checker")
    await service.start(runs, user_id=user_id, item_id=item["id"])
    await _settle(service, item["id"])
    blocked = await state.work_item_repo.get(item["id"], user_id=user_id)
    # Even an item that needs no acceptance waits: only the owner may overrule a reviewer.
    assert blocked["status"] == "blocked" and blocked["waiting_on"] == "acceptance"
    assert "still asks for changes after 2 rounds" in blocked["blocked_reason"] and blocked["history"][-1]["objection"] == "Add a footer"
    assert [h["kind"] for h in blocked["history"]].count("review") == 3
    assert "What the reviewer still asked for" in (await service._result_note(user_id, blocked, [], [], aside="outputs/VF-1"))([])
    done = await service.accept(runtime[2], user_id=user_id, item_id=item["id"])
    assert (done["status"], done["blocked_reason"]) == ("done", None)


@pytest.mark.asyncio
async def test_a_team_lead_plans_and_subtasks_build_on_each_other(board):
    from vassilflow.config.paths import get_paths

    runs, state, user_id, service, written = board
    plan = '```subtasks\n[{"title": "API layer", "description": "routes", "assignee": "backend"}, {"title": "Page", "description": "UI", "assignee": "builder"}]\n```'
    state.chat_model = Script([], plan=plan)
    team = await state.agent_team_repo.create(user_id=user_id, name="Web", lead_agent="lead", reviewer_agent="checker", members=[{"agent": "backend", "role": "API"}, {"agent": "builder", "role": "UI"}])
    item = await state.work_item_repo.create(user_id=user_id, acceptance=False, title="Web app", status="todo", assignee_kind="team", assignee=team["id"])
    await service.start(runs, user_id=user_id, item_id=item["id"])
    await _settle(service, item["id"])
    parent = await state.work_item_repo.get(item["id"], user_id=user_id)
    assert parent["status"] == "done", parent["blocked_reason"]
    children = await state.work_item_repo.list(user_id=user_id, parent_id=item["id"])
    assert [(c["title"], c["assignee"], c["status"]) for c in children] == [("API layer", "backend", "done"), ("Page", "builder", "done")]
    # Every step is told its files, and a reviewer only the changed ones.
    lead, *workers = [p for p in state.chat_model.seen if p.startswith(("You lead", "# Work item"))]
    assert "## Your files" not in lead and "backend.html" not in workers[0]
    assert "- /mnt/user-data/workspace/backend.html" in workers[1]
    reviews = [p for p in state.chat_model.seen if p.startswith("You review")]
    assert "- /mnt/user-data/workspace/backend.html" in reviews[0] and "- /mnt/user-data/workspace/page.html" in reviews[1] and "backend.html" not in reviews[1]
    # A reviewer learns which parts are still to come, so their absence is no reason for changes.
    first, second, whole = reviews
    assert "Judge this subtask only" in first and "Page (`builder`)" in first
    assert "Judge this subtask only" in second and "Open subtasks" not in second
    # The last review is the only one that looks at everything, also when the subtasks ran one after another.
    assert "Judge this subtask only" not in whole and "every review so far looked at one subtask only" in whole
    assert "every review so far" not in first + second and "backend.html" in whole and "page.html" in whole
    # The second subtask started from the first one's merged result.
    assert written[1][1] == ["backend.html"]
    home = get_paths().sandbox_user_data_dir(parent["home_thread_id"], user_id=user_id) / "workspace"
    assert sorted(p.name for p in home.glob("*.html")) == ["backend.html", "page.html"]
    assert [h["kind"] for h in parent["history"]] == ["started", "planned", "merged", "merged", "combined_review", "done"]


@pytest.mark.asyncio
async def test_a_wish_that_the_lead_gave_to_nobody_is_found_before_the_result_goes_to_the_owner(board):
    _, state, user_id, _, _ = board
    missing = {"kind": "request", "file": "", "problem": "Nobody made the export", "proof": "The owner asked for an export", "fix": "Add it"}

    class Lead(Script):
        async def ainvoke(self, messages):
            prompt = str(messages[-1].content)
            if prompt.startswith("You lead") and "changes in the combined result" in prompt:
                assert "Nobody made the export" in prompt
                self.plan = _plan(("API export", "backend"))
            return await super().ainvoke(messages)

    state.chat_model = Lead(["APPROVE", "APPROVE", [missing]], plan=_plan(("API layer", "backend"), ("Page", "builder")))
    item = await _team_item(state, user_id)
    parent, subtasks = await _run_item(board, item["id"])
    assert parent["status"] == "done", parent["blocked_reason"]
    assert [s["title"] for s in subtasks] == ["API layer", "Page", "API export"]
    assert [h.get("decision") for h in parent["history"] if h["kind"] == "combined_review"] == ["CHANGES", "APPROVE"]


@pytest.mark.parametrize(
    ("tester", "not_run"),
    [
        (None, True),
        # Tests of the first subtask say nothing about what the second one made of it.
        ("# Work item VF-2", True),
        ("# Work item VF-3", False),
        ("You review work item VF-3", False),
        ("You review work item VF-1", False),
    ],
)
@pytest.mark.asyncio
async def test_the_owner_learns_whether_tests_ran_on_the_result_as_it_is(board, monkeypatch, tester, not_run):
    runs, state, user_id, _, _ = board

    async def run_verification(self, *, thread_id, run_id):
        ran = tester is not None and state.chat_model.seen[-1].startswith(tester)
        return {"verdict": "unverified", "tests": {"after_last_write": "passed" if ran else None}}

    monkeypatch.setattr(type(runs), "run_verification", run_verification)
    state.chat_model = Script([], plan=_plan(("API layer", "backend"), ("Page", "builder")))
    parent, _ = await _run_item(board, (await _team_item(state, user_id, acceptance=True))["id"])
    ready = parent["history"][-1]
    assert (parent["waiting_on"], ready["kind"], ready.get("not_run", False)) == ("acceptance", "ready", not_run)


def _tests(state="passed", **more):
    return {"state": state, "folder": "shop", "passed": 3, "failed": len(more.get("broken", [])), **more}


_BROKEN = {"test": "tests/test_a.py::test_total", "error": "    assert total() == 4\nE   assert 3 == 4"}
_OTHER = {"test": "tests/test_b.py::test_name", "error": "E   NameError: name 'x' is not defined"}


@pytest.fixture
def checks(board, monkeypatch):
    """The project's checks are on; each run of the tests by the server takes the next answer."""
    runs, state, _, _, _ = board
    answers: list = []
    asked: list[dict] = []

    async def create_thread(self, *, project_id=None, _create=type(runs).create_thread, **kwargs):
        # The project exists only for the board here, not for the threads.
        return await _create(self, **kwargs)

    async def project(project_id, *, user_id):
        return {"id": project_id, "status": "active", "checks": {"environment": "Python", "entry": "app:app"}}

    def check_tests(image, **kwargs):
        asked.append({"image": image, **kwargs, "seen": len(state.chat_model.seen)})
        answer = answers.pop(0) if answers else _tests()
        if isinstance(answer, Exception):
            raise answer
        return answer

    from vassilflow.config.app_config import get_app_config, set_app_config

    config = get_app_config().model_dump()
    config["project_checks"] = {"environments": [{"name": "Python", "image_id": "sha256:" + "d" * 64}]}
    set_app_config(type(get_app_config()).model_validate(config))
    state.project_repo = SimpleNamespace(get=project)
    monkeypatch.setattr(type(runs), "create_thread", create_thread)
    monkeypatch.setattr(work_board, "check_tests", check_tests)
    monkeypatch.setattr(work_board, "check_pages", lambda image, **kwargs: pytest.fail("No browser is configured"))
    return answers, asked


async def _checked_item(state, user_id, **fields):
    return await state.work_item_repo.create(user_id=user_id, title="Shop", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent="checker", project_id="p1", **fields)


@pytest.mark.asyncio
async def test_the_server_sends_a_broken_test_back_without_a_review(board, checks):
    _, state, user_id, _, _ = board
    answers, asked = checks
    answers += [_tests("failed", broken=[_BROKEN]), _tests(removed=["tests/test_a.py::test_old"], old_failures=["tests/test_c.py::test_c"])]
    state.chat_model = Script(["APPROVE"])
    item, _ = await _run_item(board, (await _checked_item(state, user_id))["id"])
    assert [(h["kind"], h.get("decision")) for h in item["history"]] == [("started", None), ("work", None), ("checks", "CHANGES"), ("work", None), ("checks", "APPROVE"), ("review", "APPROVE"), ("ready", None)]
    prompts = [p for p in state.chat_model.seen if p.startswith(("# Work item", "You review"))]
    assert [p.startswith("You review") for p in prompts] == [False, False, True]
    assert "The server ran the project's tests and opened its pages" in prompts[1] and "tests/test_a.py::test_total: assert 3 == 4" in prompts[1]
    [point] = item["history"][2]["points"]
    assert (point["kind"], point["file"], point["tries"]) == ("broken", "tests/test_a.py", 1)
    assert "broken" not in item["history"][2]["checks"]["tests"]
    assert asked[0]["image"] == "sha256:" + "d" * 64 and asked[0]["changed"] == ["workspace/page.html"]
    brief = (work_board.WorkBoardService._user_data(user_id, item["history"][5]["thread_id"]) / work_board._REVIEW_BRIEF).read_text(encoding="utf-8")
    assert "3 passed, 0 failed because of this work" in brief and "are gone now; find out whether the task is the reason: tests/test_a.py::test_old" in brief and "Failed before this work too" in brief
    ready = item["history"][-1]
    assert "not_run" not in ready and ready["checks"]["tests"]["removed"] == ["tests/test_a.py::test_old"]


@pytest.mark.asyncio
async def test_the_server_sends_a_broken_page_back_too(board, checks, monkeypatch):
    from vassilflow.config.app_config import get_app_config

    _, state, user_id, _, _ = board
    get_app_config().project_checks.browser = "chrome"
    monkeypatch.setattr(work_board, "page_browser", lambda config: config.project_checks.browser)
    problem = {"page": "/", "text": "ReferenceError: total is not defined"}
    runs = [
        {"state": "failed", "opened": ["/"], "problems": [problem, {"page": "/", "text": "GET /a returned 500", "proof": "no table"}]},
        {"state": "failed", "opened": ["/"], "problems": [problem]},
        {"state": "passed", "opened": ["/", "/orders"], "outside": ["https://cdn.example/x.js"]},
    ]
    asked = []

    def check_pages(image, **kwargs):
        asked.append(kwargs)
        return runs.pop(0)

    monkeypatch.setattr(work_board, "check_pages", check_pages)
    # A project without tests still has pages.
    answers, _ = checks
    answers += [{"state": "not_run", "why": "no_tests"}] * 3
    state.chat_model = Script(["APPROVE"])
    item, _ = await _run_item(board, (await _checked_item(state, user_id))["id"])
    found = [h for h in item["history"] if h["kind"] == "checks"]
    assert [h["decision"] for h in found] == ["CHANGES", "CHANGES", "APPROVE"] and not any("tests" in h for h in found)
    assert [(p["test"], p["tries"]) for p in found[1]["points"]] == [("page /: ReferenceError: total is not defined", 2)]
    assert found[0]["points"][1]["proof"] == "no table" and found[0]["checks"]["pages"]["problems"][1] == {"page": "/", "text": "GET /a returned 500"}
    assert (asked[0]["browser"], asked[0]["entry"]) == ("chrome", "app:app")
    prompts = [p for p in state.chat_model.seen if p.startswith(("# Work item", "You review"))]
    assert "`try_project_page`" in prompts[0] and "page /: GET /a returned 500" in prompts[1]
    brief = (work_board.WorkBoardService._user_data(user_id, item["history"][-2]["thread_id"]) / work_board._REVIEW_BRIEF).read_text(encoding="utf-8")
    assert "/, /orders. It found no new errors" in brief and "https://cdn.example/x.js" in brief and "no tests were found" in brief
    ready = item["history"][-1]
    assert ready["not_run"] is True and ready["checks"]["pages"]["opened"] == ["/", "/orders"]


@pytest.mark.asyncio
async def test_a_stop_at_the_servers_check_keeps_what_the_reviewer_asked_for(board, checks):
    _, state, user_id, _, _ = board
    answers, _ = checks
    answers += [_tests(), *[_tests("failed", broken=[_BROKEN])] * 3]
    state.chat_model = Script([[{"kind": "request", "problem": "No search"}]])
    item, _ = await _run_item(board, (await _checked_item(state, user_id))["id"])
    # No reviewer looked again, so nobody knows whether that point is solved.
    ready = item["history"][-1]
    assert (item["waiting_on"], ready["kind"]) == ("acceptance", "ready")
    assert [point["problem"] for point in ready["objection_points"]] == ["tests/test_a.py::test_total: assert 3 == 4", "No search"]


@pytest.mark.parametrize("keep", [False, True])
@pytest.mark.asyncio
async def test_sessions_keep_only_the_states_between_their_runs(board, monkeypatch, keep):
    from app.gateway.checkpoint_retention import _step_links, run_boundaries

    _, state, user_id, service, _ = board
    monkeypatch.setattr(service.settings(), "keep_session_steps", keep)
    state.chat_model = Script(["CHANGES", "APPROVE"])
    item = await state.work_item_repo.create(user_id=user_id, acceptance=False, title="Page", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent="checker")
    item, _ = await _run_item(board, item["id"])
    assert item["status"] == "done", item["blocked_reason"]
    sessions = {entry["thread_id"] for entry in item["history"] if entry["kind"] in ("work", "review")}
    assert len(sessions) == 3
    for thread_id in sessions:
        links = await _step_links(state.checkpointer, thread_id)
        assert (len(run_boundaries(links)) < len(links)) is keep


@pytest.mark.asyncio
async def test_work_goes_on_when_its_session_cannot_be_cleaned(board, monkeypatch):
    from app.gateway import checkpoint_retention

    _, state, user_id, _, _ = board

    async def fails(*args, **kwargs):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(checkpoint_retention, "enforce_run_boundary_retention", fails)
    state.chat_model = Script([])
    item = await state.work_item_repo.create(user_id=user_id, acceptance=False, title="Page", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent="checker")
    item, _ = await _run_item(board, item["id"])
    assert item["status"] == "done", item["blocked_reason"]


@pytest.mark.parametrize("other_first", [False, True])
@pytest.mark.asyncio
async def test_work_stops_when_the_same_test_keeps_failing(board, checks, other_first):
    _, state, user_id, _, _ = board
    answers, _ = checks
    # Another test starts its own count.
    answers += [_tests("failed", broken=[_OTHER])] * other_first + [_tests("failed", broken=[_BROKEN])] * 3
    state.chat_model = Script(["APPROVE"])
    item, _ = await _run_item(board, (await _checked_item(state, user_id))["id"])
    found = [h for h in item["history"] if h["kind"] == "checks"]
    assert [h["points"][0]["tries"] for h in found] == [1] * other_first + [1, 2, 3]
    # The owner decides on it; a reviewer was never asked.
    ready = item["history"][-1]
    assert (item["waiting_on"], ready["kind"], ready["objection_points"][0]["test"]) == ("acceptance", "ready", _BROKEN["test"])
    assert ready["stop"]["code"] == "same_point" and "The server still finds the same errors after 2 rounds" in item["blocked_reason"] and ready["checks"]["tests"]["state"] == "failed"
    assert not any(p.startswith("You review") for p in state.chat_model.seen)


@pytest.mark.parametrize("answer", [{"state": "not_run", "why": "unavailable"}, RuntimeError("docker is gone")])
@pytest.mark.asyncio
async def test_tests_that_cannot_run_never_hold_the_work_up(board, checks, answer):
    _, state, user_id, _, _ = board
    answers, _ = checks
    answers += [answer]
    state.chat_model = Script(["APPROVE"])
    item, _ = await _run_item(board, (await _checked_item(state, user_id))["id"])
    ready = item["history"][-1]
    assert [h["kind"] for h in item["history"]] == ["started", "work", "checks", "review", "ready"]
    assert ready["not_run"] is True and ready["checks"] == {"tests": {"state": "not_run", "why": "unavailable"}}


@pytest.mark.asyncio
async def test_an_items_card_says_why_nobody_ran_tests_and_its_owner_can_run_them(board, checks):
    runs, state, user_id, service, _ = board
    answers, asked = checks
    state.chat_model = Script(["APPROVE"])
    item = await state.work_item_repo.create(user_id=user_id, title="Shop", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent="checker")
    with pytest.raises(work_board.BoardError, match="no result to check"):
        await service.check(user_id=user_id, item_id=item["id"])
    item, _ = await _run_item(board, item["id"])
    assert item["history"][-1]["checks"]["tests"] == {"state": "not_run", "why": "no_project"} and not asked
    with pytest.raises(work_board.BoardError, match="Give the item a project"):
        await service.check(user_id=user_id, item_id=item["id"])
    await state.work_item_repo.update(item["id"], user_id=user_id, project_id="p1")
    # The newest run counts, for the card and for whoever works on it next.
    answers += [_tests("failed", broken=[_OTHER]), _tests("failed", broken=[_BROKEN])]
    await service.check(user_id=user_id, item_id=item["id"])
    checked = await service.check(user_id=user_id, item_id=item["id"])
    last = checked["history"][-1]
    # Only the card changes: the owner decides what to do with it.
    assert (checked["status"], checked["waiting_on"], last["kind"], last["decision"], last["by_owner"]) == ("blocked", "acceptance", "checks", None, True)
    await service.start(runs, user_id=user_id, item_id=item["id"], notes="Fix that")
    await _settle(service, item["id"])
    prompt = [p for p in state.chat_model.seen if p.startswith("# Work item")][-1]
    assert "Fix that" in prompt and "tests/test_a.py::test_total: assert 3 == 4" in prompt and _OTHER["test"] not in prompt


@pytest.mark.asyncio
async def test_a_broken_test_gets_one_fix_when_reviews_are_off(board, checks):
    _, state, user_id, service, _ = board
    answers, _ = checks
    service.settings().max_review_rounds = 0
    answers += [_tests("failed", broken=[_BROKEN])] * 2
    state.chat_model = Script([])
    item, _ = await _run_item(board, (await _checked_item(state, user_id))["id"])
    assert [h["kind"] for h in item["history"]] == ["started", "work", "checks", "work", "checks", "ready"]
    assert "after 1 round:" in item["blocked_reason"] and not any(p.startswith("You review") for p in state.chat_model.seen)


def test_what_did_not_run_is_no_approval_and_what_the_owner_took_is_no_point():
    from app.gateway.work_checks import checks_entry, checks_text

    assert checks_entry(_tests(), None)["decision"] == "APPROVE"
    for part in ({"missing": ["billing"]}, {"offline": ["tests/test_a.py::test_mail"]}):
        assert checks_entry(_tests(**part), None)["decision"] is None
    problem, old = {"page": "/", "text": "GET /a returned 500", "proof": "x"}, {"page": "/", "text": "ReferenceError: menu"}
    pages = {"state": "failed", "opened": ["/"], "problems": [problem], "old": [old]}
    entry = checks_entry(_tests("failed", broken=[_BROKEN]), pages, settled={_BROKEN["test"]})
    assert (entry["decision"], [p["test"] for p in entry["points"]]) == ("CHANGES", ["page /: GET /a returned 500"])
    assert entry["checks"]["tests"]["failed_tests"] == [_BROKEN["test"]] and entry["checks"]["pages"]["old"] == [old]
    assert "Broken before this work too, so it is not its fault: /: ReferenceError: menu" in checks_text(entry["checks"])
    entry = checks_entry(_tests("failed", broken=[_BROKEN]), None, settled={_BROKEN["test"]})
    assert (entry["decision"], entry["points"]) == (None, [])


@pytest.mark.asyncio
async def test_a_part_that_was_taken_as_it_is_keeps_its_errors(board, checks, tmp_path):
    _, state, user_id, service, _ = board
    answers, _ = checks
    parent = await _checked_item(state, user_id)
    first, second = await state.work_item_repo.write_plan(parent["id"], user_id=user_id, subtasks=[{"title": "A"}, {"title": "B"}])
    state.chat_model = Script([])
    folders = {"seed": tmp_path / "seed", "home": tmp_path / "home", "changed": []}
    answers += [_tests("failed", broken=[_BROKEN])] * 2
    found = work_board._last(await service._check(user_id, first, **folders, alone=False), "checks")
    assert (found["decision"], [p["test"] for p in found["points"]]) == (None, [_BROKEN["test"]])
    # A later part that changed no file says nothing new about the result.
    whole = {**parent, "history": [{"kind": "merged", "subtask": first["id"], "files": ["a"]}, {"kind": "merged", "subtask": second["id"], "files": []}]}
    assert (await service._found(user_id, whole))["tests"]["failed_tests"] == [_BROKEN["test"]]
    await service._set(user_id, first["id"], {"kind": "taken", "points": found["points"]})
    found = work_board._last(await service._check(user_id, parent, **folders), "checks")
    assert (found["decision"], found["points"]) == (None, [])


@pytest.mark.asyncio
async def test_the_lead_hears_the_reviewer_also_after_the_owner_ran_the_checks(board, checks):
    runs, state, user_id, service, _ = board
    answers, _ = checks
    service.settings().max_replans = 0
    state.chat_model = Script(["APPROVE", "APPROVE", [{"kind": "request", "problem": "Add a footer"}]], plan=_plan(("API layer", "backend"), ("Page", "builder")))
    parent, _ = await _run_item(board, (await _team_item(state, user_id, project_id="p1", acceptance=True))["id"])
    assert parent["waiting_on"] == "acceptance" and "Add a footer" in parent["blocked_reason"]
    stop = parent["history"][-1]["stop"]
    assert (stop["code"], stop["agent"], [point["problem"] for point in stop["points"]]) == ("rounds", "checker", ["Add a footer"])
    answers += [_tests("failed", broken=[_BROKEN])]
    await service.check(user_id=user_id, item_id=parent["id"])
    await service.start(runs, user_id=user_id, item_id=parent["id"], notes="Finish it")
    await _settle(service, parent["id"])
    prompt = [p for p in state.chat_model.seen if p.startswith("You lead")][-1]
    assert all(text in prompt for text in ("Finish it", "Add a footer", "tests/test_a.py::test_total: assert 3 == 4"))


@pytest.mark.parametrize("second", ["Page", "API notes"])
@pytest.mark.asyncio
async def test_a_part_is_not_sent_back_for_tests_that_may_need_the_others(board, checks, second):
    """While other parts are open a failure is told; on the combined result it goes to the lead."""
    _, state, user_id, _, _ = board
    answers, asked = checks
    failed = _tests("failed", broken=[_BROKEN])
    answers += [failed, _tests(), failed, _tests(), _tests()]

    class Lead(Script):
        async def ainvoke(self, messages):
            if "Add subtasks that" in str(messages[-1].content) or "combined" in str(messages[-1].content) and str(messages[-1].content).startswith("You lead"):
                self.plan = _plan(("Fix total", "backend"))
            return await super().ainvoke(messages)

    # The second one of the "API" parts writes what is there already, so only one part changed files.
    state.chat_model = Lead([], plan=_plan(("API layer", "backend"), (second, "builder")))
    parent, parts = await _run_item(board, (await _team_item(state, user_id, project_id="p1"))["id"])
    assert parent["status"] == "done", parent["blocked_reason"]
    assert [[h["decision"] for h in part["history"] if h["kind"] == "checks"] for part in parts] == [[None], ["APPROVE"], ["APPROVE"]]
    assert [(h["kind"], h["decision"]) for h in parent["history"] if h["kind"] in ("checks", "combined_review")] == [("checks", "CHANGES"), ("checks", "APPROVE"), ("combined_review", "APPROVE")]
    assert parts[2]["title"] == "Fix total" and any("tests/test_a.py::test_total" in p for p in state.chat_model.seen if p.startswith("You lead"))
    assert len(asked) == 5


@pytest.mark.asyncio
async def test_a_bad_plan_is_retried_once_then_blocks(board):
    runs, state, user_id, service, _ = board
    state.chat_model = Script([], plan="I would rather not plan")
    team = await state.agent_team_repo.create(user_id=user_id, name="Web", lead_agent="lead", members=[{"agent": "builder", "role": "UI"}])
    item = await state.work_item_repo.create(user_id=user_id, acceptance=False, title="Web app", status="todo", assignee_kind="team", assignee=team["id"])
    await service.start(runs, user_id=user_id, item_id=item["id"])
    await _settle(service, item["id"])
    blocked = await state.work_item_repo.get(item["id"], user_id=user_id)
    assert blocked["status"] == "blocked" and "rejected twice" in blocked["blocked_reason"]
    assert [h["kind"] for h in blocked["history"]].count("plan_rejected") == 2


def _plan(*entries: tuple) -> str:
    return "```subtasks\n" + json.dumps([{"title": title, "description": f"{title} work", "assignee": agent, **({"after": after[0]} if after else {})} for title, agent, *after in entries]) + "\n```"


async def _team_item(state, user_id, **fields):
    team = await state.agent_team_repo.create(user_id=user_id, name="Web", lead_agent="lead", reviewer_agent="checker", members=[{"agent": "backend", "role": "API"}, {"agent": "builder", "role": "UI"}])
    return await state.work_item_repo.create(user_id=user_id, title="Web app", description="Both halves", status="todo", assignee_kind="team", assignee=team["id"], **{"acceptance": False, **fields})


async def _run_item(board, item_id):
    runs, state, user_id, service, _ = board
    await service.start(runs, user_id=user_id, item_id=item_id)
    await _settle(service, item_id)
    subtasks = await state.work_item_repo.list(user_id=user_id, parent_id=item_id)
    return await state.work_item_repo.get(item_id, user_id=user_id), subtasks


def _replan(*entries: dict) -> str:
    return "```subtasks\n" + json.dumps(list(entries)) + "\n```"


def _new(title, agent, **more):
    return {"title": title, "description": f"{title} work", "assignee": agent, **more}


@pytest.mark.asyncio
async def test_a_stopped_subtask_goes_on_with_its_files_after_the_lead_changed_the_plan(board):
    from vassilflow.config.paths import get_paths

    _, state, user_id, _, written = board
    point = {"kind": "broken", "file": "page.html", "problem": "It has no total", "proof": "Open the page", "fix": "Add one"}
    again = {**point, "again": 1}
    plan = _plan(("API layer", "backend"), ("Page", "builder"), ("Polish", "builder"))
    # The plan that forgets the stopped subtask is refused.
    replans = [_replan(_new("API total", "backend")), _replan(_new("API total", "backend"), {"key": "VF-3", "description": "Show the total of the API"})]
    state.chat_model = Script(["APPROVE", [point], [again], [again]], plan=plan, replans=replans)
    item = await _team_item(state, user_id)
    parent, subtasks = await _run_item(board, item["id"])
    assert parent["status"] == "done", parent["blocked_reason"]
    assert [(s["number"], s["title"], s["status"]) for s in subtasks] == [(2, "API layer", "done"), (5, "API total", "done"), (3, "Page", "done"), (4, "Polish", "done")]
    assert [h["kind"] for h in parent["history"]] == ["started", "planned", "merged", "plan_rejected", "replanned", "merged", "merged", "merged", "combined_review", "done"]
    assert "say what happens to VF-3" in parent["history"][3]["error"]
    replanned = parent["history"][4]
    assert (replanned["key"], replanned["kept"], replanned["dropped"], [s["key"] for s in replanned["subtasks"]]) == ("VF-3", ["VF-3"], [], ["VF-5"])
    page = subtasks[2]
    assert [h["kind"] for h in page["history"]] == ["work", "review"] * 3 + ["blocked", "continued", "work", "review", "done"]
    stopped, continued = page["history"][6:8]
    assert (stopped["stop"]["code"], stopped["stop"]["fixed"], stopped["stop"]["points"]) == ("same_point", 0, [{**point, "again": True, "tries": 3}])
    assert (continued["files"], continued["before"]) == (1, ["VF-5"])
    # One session and one folder from start to end, with what was merged in the meantime.
    assert {h["thread_id"] for h in page["history"] if h["kind"] == "work"} == {page["home_thread_id"]}
    assert written[-2] == ("# Work item VF-3: Page", ["backend.html", "page.html"])
    last = [p for p in state.chat_model.seen if p.startswith("# Work item VF-3")][-1]
    assert all(text in last for text in ("Show the total of the API", "It has no total", "The lead has changed the plan", "- /mnt/user-data/workspace/backend.html"))
    prompt = next(p for p in state.chat_model.seen if "could not be finished" in p)
    for text in ("Both halves", "Page work", "still asks for changes after 2 rounds", "It has no total", "Done: wrote the page.", "- workspace/page.html", "- VF-2 API layer", "- VF-4 Polish (`builder`): Polish work"):
        assert text in prompt
    home = get_paths().sandbox_user_data_dir(parent["home_thread_id"], user_id=user_id) / "workspace"
    assert sorted(p.name for p in home.glob("*.html")) == ["backend.html", "page.html"]


@pytest.mark.asyncio
async def test_a_subtask_fixes_its_own_points_before_the_lead_gets_the_rest(board):
    _, state, user_id, _, _ = board
    own = {"kind": "broken", "file": "page.html", "problem": "It has no total"}
    elsewhere = {"kind": "elsewhere", "file": "api.py", "problem": "The API has no total"}
    replans = [_replan({"key": "VF-2", "description": "Use the total that is there"})]
    state.chat_model = Script([[own, elsewhere], [elsewhere]], plan=_plan(("Page", "builder"), ("Polish", "builder")), replans=replans)
    item = await _team_item(state, user_id)
    _, [page, _] = await _run_item(board, item["id"])
    assert [h["kind"] for h in page["history"]][:5] == ["work", "review"] * 2 + ["blocked"]
    stop = page["history"][4]["stop"]
    assert stop["code"] == "elsewhere" and [p["problem"] for p in stop["points"]] == ["The API has no total"]


@pytest.mark.asyncio
async def test_a_subtask_can_go_to_another_agent_with_its_files_or_be_dropped_with_a_reason(board):
    from vassilflow.config.paths import get_paths

    runs, state, user_id, _, written = board
    elsewhere = {"kind": "elsewhere", "file": "api.py", "problem": "The API has no total"}
    plan = _plan(("Page", "builder"), ("Polish", "builder"))
    # The plan changes a second time before the other agent has begun.
    replans = [_replan(_new("Total", "builder"), {"key": "VF-2", "assignee": "backend"}, {"key": "VF-3", "drop": "Nobody asked for it"})]
    replans.append(_replan({"key": "VF-4", "drop": "The API has one"}, {"key": "VF-2", "description": "Use the total that is there"}))
    state.chat_model = Script([[elsewhere], [elsewhere]], plan=plan, replans=replans)
    item = await _team_item(state, user_id)
    parent, [polish, _, page] = await _run_item(board, item["id"])
    assert parent["status"] == "done", parent["blocked_reason"]
    # What the subtask cannot change goes to the lead at once, not back to the worker.
    assert [h["kind"] for h in page["history"]] == ["work", "review", "blocked", "continued", "continued", "work", "review", "done"]
    assert page["history"][2]["stop"]["code"] == "elsewhere" and "from" not in page["history"][4]
    first, second = [h for h in page["history"] if h["kind"] == "work"]
    assert (first["agent"], second["agent"], page["assignee"]) == ("builder", "backend", "backend")
    assert page["history"][3]["from"] == "builder" and page["history"][3]["thread_id"] == first["thread_id"] != second["thread_id"] == page["home_thread_id"]
    assert written[-1] == ("# Work item VF-2: Page", ["page.html"])
    last = [p for p in state.chat_model.seen if p.startswith("# Work item")][-1]
    assert "with the agent `builder` until now" in last and "Done: wrote the page." in last and "The API has no total" in last and "Use the total that is there" in last
    assert (polish["status"], polish["history"][-1]["kind"], polish["history"][-1]["reason"]) == ("cancelled", "replaced", "Nobody asked for it")
    changes = [h for h in parent["history"] if h["kind"] == "replanned"]
    assert [(h["dropped"][0]["key"], h["kept"]) for h in changes] == [("VF-3", ["VF-2"]), ("VF-4", ["VF-2"])]
    assert (get_paths().sandbox_user_data_dir(parent["home_thread_id"], user_id=user_id) / "workspace" / "page.html").is_file()


@pytest.mark.parametrize(("limit", "fail_work", "replanned"), [(0, False, 0), (1, False, 1), (2, False, 2), (2, True, 0)])
@pytest.mark.asyncio
async def test_replanning_is_bounded_and_leaves_provider_errors_to_the_user(board, limit, fail_work, replanned):
    _, state, user_id, service, _ = board
    service.settings().max_replans = limit
    state.chat_model = Script(["CHANGES"] * 20, plan=_plan(("Page", "builder")), replans=[_replan({"key": "VF-2", "description": f"Page {n}"}) for n in (1, 2)], fail_work=fail_work)
    item = await _team_item(state, user_id)
    parent, [subtask] = await _run_item(board, item["id"])
    assert parent["status"] == "blocked" and parent["waiting_on"] == "subtask"
    assert "Subtask VF-2 is blocked" in parent["blocked_reason"] and parent["history"][-1]["stop"] == {"code": "subtasks", "keys": ["VF-2"]}
    assert ("provider down" in parent["blocked_reason"]) == fail_work
    assert [h["kind"] for h in parent["history"]].count("replanned") == replanned
    assert subtask["status"] == "blocked" and work_board.can_take(subtask) is not fail_work
    # Each new plan opens a new set of rounds.
    assert [h["kind"] for h in subtask["history"]].count("work") == (1 if fail_work else 3 * (replanned + 1))


@pytest.mark.parametrize(
    ("reviews", "stop"),
    [
        # A new point at every review: the work gets on, so only the last bound ends it.
        ([[{"kind": "broken", "problem": f"Point {n}"}] for n in range(9)], {"code": "rounds", "rounds": 4, "fixed": 3}),
        # One point that holds through both fixes, next to one that got solved.
        ([[{"kind": "broken", "problem": "A"}, {"kind": "request", "problem": "B"}]] + [[{"kind": "request", "problem": "B", "again": n}] for n in (2, 1)], {"code": "same_point", "rounds": 3, "fixed": 1}),
        # Four rounds, more than one point gets, and then nothing that blocks.
        ([[{"kind": "contract", "problem": f"Point {n}"}] for n in range(3)] + [[{"kind": "note", "problem": "A name"}]], None),
    ],
)
@pytest.mark.asyncio
async def test_work_goes_on_while_the_points_get_solved(board, reviews, stop):
    _, state, user_id, service, _ = board
    service.settings().max_work_rounds = 4
    state.chat_model = Script(reviews)
    item = await state.work_item_repo.create(user_id=user_id, title="Page", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent="checker")
    item, _ = await _run_item(board, item["id"])
    ready = item["history"][-1]
    assert (item["waiting_on"], ready["kind"], ready["not_run"]) == ("acceptance", "ready", True)
    works = [h for h in item["history"] if h["kind"] == "work"]
    if stop is None:
        assert len(works) == 4 and "objection" not in ready
        assert ready["points"] == [{"kind": "note", "file": "", "problem": "A name", "proof": "", "fix": "", "key": "VF-1"}]
    else:
        assert len(works) == stop["rounds"] and len(ready["objection_points"]) == 1
        # The inbox puts this into words; without it the owner reads the server's own.
        assert {key: ready["stop"][key] for key in stop} == stop
    # The worker gets the points that block, never the small ones.
    assert not any("A name" in p for p in state.chat_model.seen if p.startswith("# Work item"))


@pytest.mark.asyncio
async def test_a_reviewer_gets_a_second_try_when_its_points_cannot_be_read(board):
    _, state, user_id, _, _ = board

    class Reviewer(Script):
        async def ainvoke(self, messages):
            prompt = str(messages[-1].content)
            if prompt.startswith("You review"):
                return AIMessage(content="It looks good to me.")
            if prompt.startswith("Your answer could not be read"):
                self.seen.append(prompt)
                return AIMessage(content=self.reviews.pop(0))
            return await super().ainvoke(messages)

    for answer, decision, waiting_on in ((_points(), "APPROVE", "acceptance"), ("Still good.", None, "user")):
        state.chat_model = Reviewer([answer])
        item = await state.work_item_repo.create(user_id=user_id, title="Page", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent="checker")
        item, _ = await _run_item(board, item["id"])
        assert item["waiting_on"] == waiting_on and [h["decision"] for h in item["history"] if h["kind"] == "review"] == [decision]
        assert "no ```points block" in state.chat_model.seen[-1]
    assert item["history"][-1]["stop"] == {"code": "no_verdict", "agent": "checker"}


@pytest.mark.asyncio
async def test_what_the_owner_says_reaches_every_agent_and_a_part_can_be_taken_as_it_is(board, monkeypatch):
    from vassilflow.config.paths import get_paths

    runs, state, user_id, service, _ = board
    service.settings().max_replans = 0
    wish = {"kind": "request", "file": "page.html", "problem": "No red title", "proof": "Make it red"}
    small = {"kind": "note", "problem": "A long name"}
    held = [[wish, small]] + [[{**wish, "again": 1}, small]] * 2
    state.chat_model = Script(held + held, plan=_plan(("Page", "builder"), ("API", "backend")))
    item = await _team_item(state, user_id)
    parent, [page, _] = await _run_item(board, item["id"])
    assert parent["waiting_on"] == "subtask" and work_board.can_take(page)

    async def go(action):
        await action
        await _settle(service, item["id"])
        return await state.work_item_repo.get(item["id"], user_id=user_id), await state.work_item_repo.list(user_id=user_id, parent_id=item["id"])

    seen = len(state.chat_model.seen)
    parent, [page, api] = await go(service.start(runs, user_id=user_id, item_id=item["id"], notes="Red means #c00"))
    assert parent["waiting_on"] == "subtask"
    reviews = [p for p in state.chat_model.seen[seen:] if p.startswith("You review")]
    assert len(reviews) == 3 and all("## What the owner asked for: Web app\nBoth halves" in p and "about VF-2\nRed means #c00" in p for p in reviews)
    for other in (item["id"], api["id"]):
        with pytest.raises(work_board.BoardError) as refused:
            await service.take(runs, user_id=user_id, item_id=other)
        assert refused.value.status_code == 409
    seen = len(state.chat_model.seen)
    parent, [page, api] = await go(service.take(runs, user_id=user_id, item_id=page["id"]))
    assert (page["status"], api["status"], parent["status"]) == ("done", "done", "done"), parent["blocked_reason"]
    taken = next(h for h in page["history"] if h["kind"] == "taken")
    assert [p["problem"] for p in taken["points"]] == ["No red title"]
    # It is merged as it was, and the next part starts from it knowing what the owner decided.
    assert (get_paths().sandbox_user_data_dir(parent["home_thread_id"], user_id=user_id) / "workspace" / "page.html").is_file()
    [worker, review, whole] = state.chat_model.seen[seen:]
    assert all("Red means #c00" in p and "I take VF-2 as it is" in p and "No red title" in p for p in (worker, review, whole))
    # Both the open point and the small one are left for the owner.
    points = await service._small_points(user_id, parent)
    assert [(p["key"], p["kind"], p["problem"]) for p in points] == [("VF-2", "note", "A long name"), ("VF-2", "request", "No red title")]
    # What the owner sends back is no longer offered; the rest is, and nothing twice.
    later = {**parent, "history": [*parent["history"], {"kind": "feedback", "notes": "- A long name"}]}
    assert [p["problem"] for p in await service._small_points(user_id, later)] == ["No red title"]
    # A last review that was given the small points names what still holds; what the owner took as it is stays open.
    whole = {"kind": "combined_review", "at": "9999", "parts_noted": True, "points": [{"kind": "note", "problem": "Names are cut"}]}
    settled = {**parent, "history": [*parent["history"], whole]}
    assert [p["problem"] for p in await service._small_points(user_id, settled)] == ["No red title", "Names are cut"]


def _inbox_request(state, user_id):
    from starlette.requests import Request

    return Request({"type": "http", "app": SimpleNamespace(state=state), "headers": [], "state": {"user": SimpleNamespace(id=user_id)}})


async def _inbox(state, user_id):
    from app.gateway.routers import work_board as router_module
    from vassilflow.config.app_config import get_app_config

    return (await inspect.unwrap(router_module.inbox)(_inbox_request(state, user_id), config=get_app_config()))["entries"]


@pytest.mark.parametrize("reviewer", [None, "checker"])
@pytest.mark.asyncio
async def test_a_worker_that_asks_waits_for_the_answer_instead_of_being_done(board, reviewer):
    runs, state, user_id, _, _ = board
    state.chat_model = Script([])
    state.chat_model.questions = ["Which footer text?"]
    item = await state.work_item_repo.create(user_id=user_id, acceptance=False, title="Page", description="Build it", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent=reviewer)
    asked, _ = await _run_item(board, item["id"])
    assert (asked["status"], asked["waiting_on"]) == ("blocked", "user") and "builder asks: Which footer text?" in asked["blocked_reason"]
    assert asked["history"][-1]["stop"] == {"code": "asks", "agent": "builder", "question": "Which footer text?"}
    assert not any(p.startswith("You review") for p in state.chat_model.seen)
    # One entry for it: the thread that holds the question is linked, not listed again.
    assert [(e["kind"], e["thread_id"], e["stop"]["code"]) for e in await _inbox(state, user_id)] == [("work_item", asked["home_thread_id"], "asks")]
    chat = {"thread_id": asked["home_thread_id"]}
    run = await runs.start(**chat, input={"messages": [{"type": "human", "content": "The footer says 2026"}]})
    await runs.wait(**chat, run_id=run.run_id, timeout=10)
    done, _ = await _run_item(board, item["id"])
    assert done["status"] == "done", done["blocked_reason"]
    assert await _inbox(state, user_id) == []
    # The reviewer has its own thread and learns there what the user answered.
    reviews = [h for h in done["history"] if h["kind"] == "review"]
    assert len(reviews) == bool(reviewer) and [h["told"] for h in done["history"] if h.get("told")] == [["The footer says 2026"]]
    assert ["Asked: Which footer text?\nThe footer says 2026" in p for p in state.chat_model.seen if p.startswith("You review")] == [True] * len(reviews)
    # In that chat the agent may need an approval; the card then says what holds it.
    await state.work_item_repo.update(item["id"], user_id=user_id, status="todo")
    run = await runs.start(**chat, input={"messages": [{"type": "human", "content": "approve project tool"}]})
    assert (await runs.wait(**chat, run_id=run.run_id, timeout=10)).status == "waiting_for_input"
    paused, _ = await _run_item(board, item["id"])
    assert paused["status"] == "blocked" and "A tool approval is open in the item's thread" in paused["blocked_reason"]


@pytest.mark.asyncio
async def test_a_subtask_that_asks_is_not_replanned_and_its_thread_is_linked(board):
    _, state, user_id, _, _ = board
    state.chat_model = Script([], plan=_plan(("Page", "builder")), replans=[_plan(("Other page", "builder"))])
    state.chat_model.questions = ["Which footer text?"]
    item = await _team_item(state, user_id)
    parent, [subtask] = await _run_item(board, item["id"])
    assert parent["waiting_on"] == "subtask" and "Subtask VF-2 is blocked: builder asks: Which footer text?" in parent["blocked_reason"]
    assert {e["key"]: (e["thread_id"], e["stop"]["code"]) for e in await _inbox(state, user_id)} == dict.fromkeys(("VF-1", "VF-2"), (subtask["home_thread_id"], "asks"))


@pytest.mark.asyncio
async def test_the_inbox_lists_open_questions_and_approvals_of_chats_only(board):
    from app.gateway.harness_search import THREAD_ROLE_KEY as HARNESS_ROLE_KEY
    from app.gateway.routers import work_board as router_module
    from vassilflow.config.app_config import get_app_config
    from vassilflow.persistence.thread_meta.base import THREAD_ARCHIVED_METADATA_KEY

    runs, state, user_id, _, _ = board

    async def chat(prompt, *, stop=False, **metadata):
        thread_id = await runs.create_thread(metadata=metadata)
        run = await runs.start(thread_id=thread_id, input={"messages": [{"type": "human", "content": prompt}]})
        if stop:
            while (await state.thread_store.get(thread_id, user_id=user_id))["status"] != "running":
                await asyncio.sleep(0.01)
            await runs.cancel_and_drain(thread_id=thread_id, run_id=run.run_id)
        await runs.settle(thread_id=thread_id, run_id=(await runs.wait(thread_id=thread_id, run_id=run.run_id, timeout=10)).run_id)
        return thread_id

    question, approval = await chat("clarify project task"), await chat("approve")
    await chat("hello")
    stopped = await chat("wait", stop=True)
    await chat("clarify project task", **{HARNESS_ROLE_KEY: "rollout"})
    archived = await chat("clarify project task")
    await state.thread_store.update_metadata(archived, {THREAD_ARCHIVED_METADATA_KEY: True}, user_id=user_id)
    assert (await state.thread_store.get(stopped, user_id=user_id))["status"] == "interrupted"
    entries = {e["thread_id"]: e for e in await _inbox(state, user_id)}
    assert {thread_id: e["reason"] for thread_id, e in entries.items()} == {question: "waiting_for_input", approval: "approval"}

    # A hidden question stays away until the chat asks again, and hiding is no activity in the chat.
    async def hide(run_id):
        await inspect.unwrap(router_module.hide_chat)(question, router_module.HideChatRequest(run_id=run_id), _inbox_request(state, user_id), config=get_app_config())
        return {e["thread_id"] for e in await _inbox(state, user_id)}

    before = (await state.thread_store.get(question, user_id=user_id))["updated_at"]
    assert await hide(entries[question]["run_id"]) == {approval}
    assert (await state.thread_store.get(question, user_id=user_id))["updated_at"] == before
    assert await hide(None) == {question, approval}
    assert await hide(entries[question]["run_id"]) == {approval}
    again = await runs.start(thread_id=question, input={"messages": [{"type": "human", "content": "clarify project task"}]})
    await runs.settle(thread_id=question, run_id=(await runs.wait(thread_id=question, run_id=again.run_id, timeout=10)).run_id)
    assert {e["thread_id"] for e in await _inbox(state, user_id)} == {question, approval}


@pytest.mark.asyncio
async def test_a_lead_that_asks_the_user_plans_again_after_the_next_start(board):
    _, state, user_id, _, written = board
    state.chat_model = Script(["CHANGES"] * 3, plan=_plan(("Page", "builder")), replans=["```needs_user\nWhich footer text?\n```", _replan({"key": "VF-2", "title": "Page with footer"})])
    item = await _team_item(state, user_id)
    parent, _ = await _run_item(board, item["id"])
    assert parent["status"] == "blocked" and parent["waiting_on"] == "user" and "Which footer text?" in parent["blocked_reason"]
    assert parent["history"][-2]["kind"] == "needs_user"
    await state.work_item_repo.update(item["id"], user_id=user_id, description="The footer says 2026")
    worked = len(written)
    parent, subtasks = await _run_item(board, item["id"])
    assert parent["status"] == "done", parent["blocked_reason"]
    assert [(s["title"], s["status"]) for s in subtasks] == [("Page with footer", "done")]
    # The lead answered first; the stopped subtask did not run before that.
    assert [title for title, _ in written[worked:]] == ["# Work item VF-2: Page with footer"]
    again = [p for p in state.chat_model.seen if "could not be finished" in p][1]
    assert "You asked the user: Which footer text?" in again and "The footer says 2026" in again


@pytest.mark.asyncio
async def test_a_resumed_item_merges_an_approved_subtask_that_was_not_merged_yet(board):
    from vassilflow.config.paths import get_paths

    _, state, user_id, _, written = board
    state.chat_model = Script([], plan=_plan(("API layer", "backend")))
    item = await _team_item(state, user_id)
    parent, _ = await _run_item(board, item["id"])
    result = get_paths().sandbox_user_data_dir(parent["home_thread_id"], user_id=user_id) / "workspace" / "backend.html"
    result.unlink()
    # The state a crash leaves between the approval and the merge.
    await state.work_item_repo.update(item["id"], user_id=user_id, status="blocked", history=[h for h in parent["history"] if h["kind"] not in ("merged", "done")])
    parent, _ = await _run_item(board, item["id"])
    assert parent["status"] == "done" and result.is_file() and len(written) == 1


# -- the owner decides ----------------------------------------------------------------


async def _finished_item(board, request, **fields):
    """An item from a chat with one file, whose agents are done with it."""
    from vassilflow.config.paths import get_paths

    runs, state, user_id, service, _ = board
    if not isinstance(getattr(state, "chat_model", None), Script):
        state.chat_model = Script([])
    source = await runs.create_thread(thread_id="chat")
    workspace = get_paths().sandbox_user_data_dir(source, user_id=user_id) / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / "index.html").write_text("<p>start</p>", encoding="utf-8")
    item = await state.work_item_repo.create(
        user_id=user_id, **{"title": "Build page", "description": "A page", "status": "todo", "assignee_kind": "agent", "assignee": "builder", "reviewer_agent": "checker", "source_thread_id": source, **fields}
    )
    await service.start(runs, user_id=user_id, item_id=item["id"])
    await _settle(service, item["id"])
    return await state.work_item_repo.get(item["id"], user_id=user_id), workspace


@pytest.mark.asyncio
async def test_an_accepted_result_goes_into_the_conversation_once(board, runtime):  # noqa: F811
    runs, state, user_id, service, _ = board
    request = runtime[2]
    ready, workspace = await _finished_item(board, request)
    assert (ready["status"], ready["waiting_on"]) == ("blocked", "acceptance") and not (workspace / "page.html").exists()
    # A tool output that the harness stored for the agent is no part of the result.
    stored = service._user_data(user_id, ready["home_thread_id"]) / "outputs" / ".tool-results" / "grep-1.txt"
    stored.parent.mkdir(parents=True, exist_ok=True)
    stored.write_text("matches", encoding="utf-8")
    with pytest.raises(work_board.BoardError, match="accept it, or send it back") as refused:
        await service.start(runs, user_id=user_id, item_id=ready["id"])
    assert refused.value.status_code == 409
    done = await service.accept(request, user_id=user_id, item_id=ready["id"])
    assert (done["status"], done["waiting_on"]) == ("done", None)
    assert {k: done["history"][-1][k] for k in ("kind", "files", "delivered")} == {"kind": "accepted", "files": ["workspace/page.html"], "delivered": True}
    assert not {"by_itself", "deleted"} & set(done["history"][-1])
    assert (workspace / "page.html").is_file() and (workspace / "index.html").read_text(encoding="utf-8") == "<p>start</p>"
    assert not (workspace.parent / "outputs" / ".tool-results").exists()
    # The chat's agent learns about it from a note that the owner does not see as a message.
    [note] = [m for m in (await runs.get_state(thread_id="chat"))["values"]["messages"] if m.get("name") == "work_board"]
    assert note["additional_kwargs"]["hide_from_ui"] is True and "/mnt/user-data/workspace/page.html" in note["content"] and "Done: wrote the page." in note["content"]
    with pytest.raises(work_board.BoardError, match="no result that waits"):
        await service.accept(request, user_id=user_id, item_id=ready["id"])
    after = await runs.start(thread_id="chat", input={"messages": [{"role": "user", "content": "thanks"}]})
    assert (await runs.wait(thread_id="chat", run_id=after.run_id, timeout=10)).status == "success"


@pytest.mark.asyncio
async def test_a_result_never_overwrites_what_the_owner_changed_meanwhile(board, runtime):  # noqa: F811
    from app.gateway.conversation_delivery import DeliveryConflictError

    runs, state, user_id, service, _ = board
    request, entered = runtime[2], runtime[3]
    ready, workspace = await _finished_item(board, request)
    (workspace / "page.html").write_text("mine", encoding="utf-8")
    # The agents deleted a file that the owner went on with.
    (service._user_data(user_id, ready["home_thread_id"]) / "workspace" / "index.html").unlink()
    (workspace / "index.html").write_text("mine too", encoding="utf-8")
    with pytest.raises(DeliveryConflictError) as conflict:
        await service.accept(request, user_id=user_id, item_id=ready["id"])
    assert conflict.value.files == ["workspace/index.html", "workspace/page.html"]
    # A chat that is answering right now keeps its files to itself.
    busy = await runs.start(thread_id="chat", input={"messages": [{"role": "user", "content": "wait"}]})
    await asyncio.wait_for(entered.wait(), 60)
    with pytest.raises(work_board.BoardError, match="working on an answer"):
        await service.accept(request, user_id=user_id, item_id=ready["id"], keep_both=True)
    await runs.cancel_and_drain(thread_id="chat", run_id=busy.run_id)
    assert (await state.work_item_repo.get(ready["id"], user_id=user_id))["waiting_on"] == "acceptance"
    done = await service.accept(request, user_id=user_id, item_id=ready["id"], keep_both=True)
    aside = workspace.parent / "outputs" / "VF-1" / "workspace" / "page.html"
    assert (workspace / "page.html").read_text(encoding="utf-8") == "mine" and "page.html" in aside.read_text(encoding="utf-8")
    assert (done["history"][-1]["files"], done["history"][-1]["aside"]) == ([], ["outputs/VF-1/workspace/page.html"])
    # The chat's agent must not take the owner's file for the result.
    [note] = [m["content"] for m in (await runs.get_state(thread_id="chat"))["values"]["messages"] if m.get("name") == "work_board"]
    assert "page.html is the user's own version; the agents' version is /mnt/user-data/outputs/VF-1/workspace/page.html" in note and "Files that changed" not in note
    assert "index.html is the user's own version; the agents had deleted it" in note and (workspace / "index.html").read_text(encoding="utf-8") == "mine too"


@pytest.mark.asyncio
@pytest.mark.parametrize("lost", ["chat", "session"])
async def test_a_result_whose_chat_or_files_are_gone_changes_no_file(board, runtime, lost):  # noqa: F811
    _, state, user_id, service, _ = board
    request = runtime[2]
    ready, workspace = await _finished_item(board, request)
    await state.thread_store.delete("chat" if lost == "chat" else ready["home_thread_id"], user_id=user_id)
    if lost == "chat":
        done = await service.accept(request, user_id=user_id, item_id=ready["id"])
        assert done["status"] == "done" and done["history"][-1]["delivered"] is False
    else:
        with pytest.raises(work_board.BoardError, match="files of this result are gone"):
            await service.accept(request, user_id=user_id, item_id=ready["id"])
    assert sorted(p.name for p in workspace.iterdir()) == ["index.html"]


# -- items that go on from a finished one ----------------------------------------------

_NOTE = {"kind": "note", "file": "page.html", "problem": "The title is plain", "fix": "Name the team"}
_NEXT = {"title": "Name the page", "description": "- The title is plain", "status": "todo", "assignee_kind": "agent", "assignee": "builder", "reviewer_agent": "checker"}
_BEFORE = "## Accepted before, and has to keep working"


@pytest.mark.asyncio
async def test_work_goes_on_from_the_chat_that_has_the_accepted_files(board, runtime):  # noqa: F811
    runs, state, user_id, service, written = board
    state.chat_model = Script([[_NOTE]])
    ready, _ = await _finished_item(board, runtime[2])

    async def follow(*points):
        return await service.follow(user_id=user_id, item_id=ready["id"], points=points, **_NEXT)

    async def left():
        item = await state.work_item_repo.get(ready["id"], user_id=user_id)
        return work_follow.link_view(item, await service.linked(user_id, [item]))["left"]

    with pytest.raises(work_board.BoardError, match="Only a finished item") as refused:
        await follow()
    assert refused.value.status_code == 409
    await service.accept(runtime[2], user_id=user_id, item_id=ready["id"])
    [point] = await left()
    assert (point["problem"], point["key"], point["given_to"]) == ("The title is plain", "VF-1", None)
    with pytest.raises(work_board.BoardError, match="or are gone"):
        await follow("unknown")
    # Both clicks of a double click arrive.
    results = await asyncio.gather(follow(point["id"], point["id"]), follow(point["id"]), return_exceptions=True)
    [new] = [r for r in results if isinstance(r, dict)]
    assert [r.status_code for r in results if isinstance(r, work_board.BoardError)] == [409]
    assert (new["number"], new["source_thread_id"], new["history"][0]["points"]) == (2, "chat", [point["id"]]) and "from_session" not in new["history"][0]
    assert (await left())[0]["given_to"] == new["id"]
    with pytest.raises(work_board.BoardError, match="already have an item"):
        await follow(point["id"])

    first_prompts = len(state.chat_model.seen)
    new, _ = await _run_item(board, new["id"])
    assert new["waiting_on"] == "acceptance" and written[-1] == ("# Work item VF-2: Name the page", ["index.html", "page.html"])
    assert not any(_BEFORE in prompt for prompt in state.chat_model.seen[:first_prompts])
    later = state.chat_model.seen[first_prompts:]
    assert [prompt.startswith("You review") for prompt in later] == [False, True] and all(_BEFORE in prompt and "### VF-1: Build page\n> A page" in prompt for prompt in later)
    # Dropped, it leaves the point for another one.
    await service.decline(user_id=user_id, item_id=new["id"])
    assert (await left())[0]["given_to"] is None and (await follow(point["id"]))["number"] == 3


@pytest.mark.asyncio
async def test_work_goes_on_from_the_session_when_no_chat_has_the_files(board, runtime, monkeypatch):  # noqa: F811
    from vassilflow.runtime.user_context import reset_current_user, set_current_user

    _, state, user_id, service, written = board
    request = runtime[2]
    request.state.auth.permissions.append("threads:delete")
    state.chat_model = Script([[_NOTE]])
    first = await state.work_item_repo.create(user_id=user_id, **{**_NEXT, "title": "Build page"}, acceptance=False)
    first_project = await state.work_item_repo.create(user_id=user_id, title="By hand", status="done", project_id="p1")
    projects = {"p1": {"id": "p1", "status": "active"}}

    async def project(project_id, *, user_id):
        return projects.get(project_id)

    state.project_repo = SimpleNamespace(get=project)
    # Its prompts quote the finished item, so nobody can move it out of that item's project here.
    assert (await service.follow(user_id=user_id, item_id=first_project["id"], points=[], **_NEXT, project_id=None))["project_id"] == "p1"
    # It could never start there, so it is not made at all.
    for projects, why in (({"p1": {"id": "p1", "status": "archived"}}, "is archived"), ({}, "was deleted")):
        with pytest.raises(work_board.BoardError, match=why) as refused:
            await service.follow(user_id=user_id, item_id=first_project["id"], points=[], **_NEXT)
        assert refused.value.status_code == 409
    first, _ = await _run_item(board, first["id"])
    # Nobody looked at this result, and its points are kept all the same.
    assert (first["status"], first["history"][-1]["kind"]) == ("done", "done")
    [point] = work_follow.link_view(first)["left"]
    second = await service.follow(user_id=user_id, item_id=first["id"], points=[point["id"]], **_NEXT, acceptance=False)
    late = await service.follow(user_id=user_id, item_id=first["id"], points=[], **_NEXT)
    assert second["source_thread_id"] is None and second["history"][0]["from_session"] is True

    copied, create_thread = [], service._create_thread

    async def spy(*args, **kwargs):
        copied.append(kwargs["copied_from"])
        return await create_thread(*args, **kwargs)

    monkeypatch.setattr(service, "_create_thread", spy)
    second, _ = await _run_item(board, second["id"])
    # The new session is under the data policies of the one that it was copied from.
    assert second["status"] == "done" and written[-1][1] == ["page.html"] and copied[0] == first["home_thread_id"]

    token = set_current_user(request.state.user)
    try:
        await service.delete(request, user_id=user_id, item_id=first["id"])
    finally:
        reset_current_user(token)
    runs_before = len(state.chat_model.seen)
    late, _ = await _run_item(board, late["id"])
    assert (late["status"], late["waiting_on"]) == ("blocked", "user") and "starts from the files of VF-1, and that item was deleted" in late["blocked_reason"]
    assert len(state.chat_model.seen) == runs_before
    # What was copied already does not need the earlier item any more.
    assert await service._source(user_id, second) == (None, None) and await service._earlier(user_id, second) is None


@pytest.mark.asyncio
async def test_files_that_never_came_to_the_chat_are_taken_from_the_session(board, runtime):  # noqa: F811
    _, state, user_id, service, _ = board
    ready, _ = await _finished_item(board, runtime[2])
    # Its owner closes work that stopped with a question, without a result.
    await state.work_item_repo.update(ready["id"], user_id=user_id, status="done", waiting_on=None)
    new = await service.follow(user_id=user_id, item_id=ready["id"], points=[], **_NEXT)
    session = (service._user_data(user_id, ready["home_thread_id"]), ready["home_thread_id"])
    assert new["source_thread_id"] is None and await service._source(user_id, new) == session
    # Its agents may be in the middle of a change there.
    await state.work_item_repo.update(ready["id"], user_id=user_id, status="todo")
    with pytest.raises(work_board._Blocked, match="files of VF-1, and that item is open again"):
        await service._source(user_id, new)
    await state.work_item_repo.update(ready["id"], user_id=user_id, status="done")
    # The session stands in for a chat that is gone by the time the work starts.
    assert await service._source(user_id, {**new, "source_thread_id": "gone", "history": [{**new["history"][0], "from_session": False}]}) == session
    never_ran = await state.work_item_repo.create(user_id=user_id, title="By hand", status="done", source_thread_id="chat")
    new = await service.follow(user_id=user_id, item_id=never_ran["id"], points=[], **_NEXT)
    assert new["source_thread_id"] == "chat" and "from_session" not in new["history"][0]


@pytest.mark.asyncio
async def test_a_whole_team_hears_the_chain_of_accepted_work_within_its_limit(board):
    _, state, user_id, service, _ = board
    items = state.work_item_repo
    oldest = await items.create(user_id=user_id, title="Shop", description="Refuse a payment above the debt", status="done")
    middle = await items.create(user_id=user_id, title="Refunds", description="Whole numbers", status="done", history=[{"kind": "follows", "item": oldest["id"], "key": "VF-1"}])
    state.chat_model = Script([], plan=_plan(("Page", "builder"), ("API", "backend")))
    item = await _team_item(state, user_id, history=[{"kind": "follows", "item": middle["id"], "key": "VF-2"}])
    item, subtasks = await _run_item(board, item["id"])
    assert item["status"] == "done" and len(subtasks) == 2
    assert {prompt.split()[0] for prompt in state.chat_model.seen} == {"You", "#"}
    assert all("### VF-2: Refunds\n> Whole numbers\n\n### VF-1: Shop\n> Refuse a payment above the debt" in prompt for prompt in state.chat_model.seen)

    # A long request pushes the older ones out, and says that something is missing.
    await items.update(middle["id"], user_id=user_id, description="x" * 2 * work_board._MAX_EARLIER_CHARS)
    earlier = await service._earlier(user_id, item)
    assert earlier.startswith("### VF-2") and "(The rest is left out.)" in earlier and earlier.endswith("(What was accepted before that is left out here.)") and "VF-1" not in earlier


@pytest.mark.asyncio
async def test_the_owner_sends_a_result_back_with_notes_for_worker_and_reviewer(board, runtime):  # noqa: F811
    runs, state, user_id, service, _ = board
    # Both rounds are used up before the owner sees the result.
    state.chat_model = Script(["CHANGES", "CHANGES", "APPROVE", "CHANGES", "CHANGES", "APPROVE"])
    ready, _ = await _finished_item(board, runtime[2])
    assert ready["review_round"] == 2
    await service.start(runs, user_id=user_id, item_id=ready["id"], notes="Add a red title")
    await _settle(service, ready["id"])
    again = await state.work_item_repo.get(ready["id"], user_id=user_id)
    # The notes open a new set of rounds, and the result waits for the owner again.
    assert again["waiting_on"] == "acceptance", again["blocked_reason"]
    kinds = [h["kind"] for h in again["history"]]
    assert kinds[kinds.index("ready") + 1 :] == ["feedback", "started", "work", "review", "work", "review", "work", "review", "ready"]
    prompts = [p for p in state.chat_model.seen if p.startswith("# Work item")]
    assert "asks for now\nAdd a red title" in prompts[3] and "Reviewer feedback" not in prompts[3] and "Add a red title" not in prompts[4]
    reviews = [p for p in state.chat_model.seen if p.startswith("You review")]
    assert ["Add a red title" in p for p in reviews] == [False] * 3 + [True] * 3


@pytest.mark.asyncio
async def test_notes_reach_the_part_that_asked_and_the_lead_plans_what_the_owner_adds(board):
    runs, state, user_id, service, _ = board
    state.chat_model = Script([], plan=_plan(("Add tests", "builder")))
    state.chat_model.questions = ["Which text?"]
    parts = [{"title": title, "assignee_kind": "agent", "assignee": agent, "reviewer_agent": "checker"} for title, agent in (("Page", "builder"), ("API", "backend"))]
    item = await state.work_item_repo.create(
        user_id=user_id, title="Shop", description="All of it", assignee_kind="agent", assignee=work_board.DEFAULT_AGENT, reviewer_agent="checker", status="blocked", waiting_on="approval", subtasks=parts
    )

    async def run(notes=None):
        await service.start(runs, user_id=user_id, item_id=item["id"], notes=notes)
        await _settle(service, item["id"])
        return await state.work_item_repo.get(item["id"], user_id=user_id), await state.work_item_repo.list(user_id=user_id, parent_id=item["id"])

    with pytest.raises(work_board.BoardError, match="ran and waits for you"):
        await run("not yet")
    # Approving runs the parts as proposed; no lead plans anything.
    parent, children = await run()
    assert parent["history"][0]["kind"] == "approved" and parent["waiting_on"] == "subtask" and not any(p.startswith("You lead") for p in state.chat_model.seen)
    parent, children = await run("Say hello")
    assert (parent["waiting_on"], [c["status"] for c in children]) == ("acceptance", ["done", "done"])
    assert [h["notes"] for h in children[0]["history"] if h["kind"] == "feedback"] == ["Say hello"] and not any(h["kind"] == "feedback" for h in parent["history"])
    parent, children = await run("Now with tests")
    assert (parent["waiting_on"], [c["title"] for c in children]) == ("acceptance", ["Page", "API", "Add tests"])
    [lead] = [p for p in state.chat_model.seen if p.startswith("You lead")]
    assert "the owner of the item asks for changes" in lead and "Now with tests" in lead and "- `backend`" in lead and "reviewer's notes" not in lead
    # A finished plan answers the notes, so they are not planned again.
    assert work_board.notes_left(parent, "planned", "replanned") == []


def test_a_plan_that_the_owner_changes_keeps_what_the_lead_leaves_out_in_its_place():
    parts = [{"id": key, "number": number, "title": key, "description": "", "assignee": "backend", "status": "todo", "depends_on": waits} for number, (key, waits) in enumerate((("api", []), ("page", ["api"]), ("docs", ["page"])), 2)]
    new = {"title": "New", "description": "d", "assignee": "backend"}

    def order(*entries, **more):
        plan, dropped = work_board.parse_replan(f"```subtasks\n{json.dumps(list(entries))}\n```", {"backend"}, 8, parts, parallel=True, **more)
        return [(entry["id"] or entry["fields"]["title"], entry["after"]) for entry in plan], dropped

    changed = {"key": "VF-3", "description": "in blue"}
    # Only changed: it still runs after what it builds on.
    assert order(changed, in_place=True)[0] == [("api", []), ("page", [1]), ("docs", [2])]
    assert order({**new, "after": []}, {**changed, "after": [1, "VF-2"]}, in_place=True)[0] == [("api", []), ("New", []), ("page", [1, 2]), ("docs", [3])]
    assert order(new, in_place=True)[0] == [("api", []), ("page", [1]), ("docs", [2]), ("New", None)]
    assert order({"key": "VF-3", "drop": "not wanted"}, new, in_place=True) == ([("api", []), ("New", None), ("docs", [1, 2])], {"page": "not wanted"})
    # After a stop the lead's list comes first, because it says what the stopped one needs.
    assert [name for name, _ in order(changed)[0]] == ["page", "api", "docs"]


class Interrupted(Script):
    """The owner says something at the first prompt that holds a text; the lead answers with the next of ``adds``."""

    def __init__(self, tell, *moments, adds=(), **kwargs):
        super().__init__([], **kwargs)
        self.tell, self.moments, self.adds, self.how = tell, list(moments), list(adds), []

    async def ainvoke(self, messages):
        prompt = str(messages[-1].content)
        if self.moments and self.moments[0][0] in prompt and prompt.startswith(self.moments[0][1]):
            self.how.append((await self.tell(self.moments.pop(0)[2]))[1])
        if prompt.startswith("You lead") and ("has said something" in prompt or "the owner of the item asks for changes" in prompt):
            self.seen.append(prompt)
            return AIMessage(content=self.adds.pop(0))
        return await super().ainvoke(messages)


@pytest.mark.asyncio
async def test_what_the_owner_says_while_a_team_works_enters_the_plan(board):
    runs, state, user_id, service, _ = board
    team = await state.agent_team_repo.create(user_id=user_id, name="Web", lead_agent="lead", reviewer_agent="checker", members=[{"agent": "backend", "role": "API"}, {"agent": "builder", "role": "UI"}])
    item = await state.work_item_repo.create(user_id=user_id, title="Shop", description="A shop", status="todo", assignee_kind="team", assignee=team["id"])

    async def tell(words):
        return await service.tell(runs, user_id=user_id, item_id=item["id"], notes=words)

    def block(*entries):
        return f"```subtasks\n{json.dumps(list(entries))}\n```"

    new = {"title": "History", "description": "Show old orders", "assignee": "backend"}
    state.chat_model = Interrupted(
        tell,
        # While the lead plans, while a subtask is worked on, and while the whole result is reviewed.
        ("Plan work item", "You lead", "In blue"),
        ("API layer", "# Work item", "With history"),
        ("You review work item VF-1:", "You review", "And a footer"),
        plan=_plan(("API layer", "backend"), ("Page", "builder")),
        adds=[block({"key": "VF-3", "description": "UI in blue"}), block(new, {"key": "VF-3"}), block({**new, "title": "Footer", "assignee": "builder"})],
    )
    await service.start(runs, user_id=user_id, item_id=item["id"])
    await _settle(service, item["id"])
    parent = await state.work_item_repo.get(item["id"], user_id=user_id)
    children = await state.work_item_repo.list(user_id=user_id, parent_id=item["id"])
    assert (parent["waiting_on"], state.chat_model.how, state.chat_model.moments) == ("acceptance", ["running"] * 3, []), [h for h in parent["history"] if h["kind"] == "plan_rejected"]
    assert [(c["title"], c["status"]) for c in children] == [("API layer", "done"), ("History", "done"), ("Page", "done"), ("Footer", "done")] and children[2]["description"] == "UI in blue"
    plans = [h for h in parent["history"] if h["kind"] in ("planned", "replanned")]
    assert [(h["kind"], h["heard"], h.get("by_owner", False)) for h in plans] == [("planned", 0, False), ("replanned", 1, True), ("replanned", 2, True), ("planned", 3, False)]
    seen = state.chat_model.seen
    adding = [p for p in seen if "has said something" in p]
    assert "## What the owner of the item says now\nIn blue\n" in adding[0] and "- VF-3 Page (`builder`)" in adding[0]
    # The next plan has only the new words as its task, and the old ones as what holds.
    assert "says now\nWith history\n" in adding[1] and "In blue" in adding[1] and "- VF-2 API layer" in adding[1]
    # Nobody but the lead reads words that are not planned yet; afterwards everybody does, and sees whose part they are.
    work, review = [p for p in seen if p.startswith(("# Work item", "You review")) and "API layer" in p.split("\n")[0]]
    assert "It builds on the result of VF-2" in work and "UI in blue" in work
    assert "In blue" in work and "With history" not in work
    # The review can start before the new plan is there or after it.
    assert "In blue" in review and ("With history" not in review or "VF-4 History (`backend`)" in review)
    assert any(p.startswith("# Work item") and "History" in p.split("\n")[0] and "With history" in p for p in seen)


@pytest.mark.asyncio
async def test_nobody_waits_for_a_rare_fault_and_it_is_fixed_when_all_parts_are_merged(board):
    from vassilflow.config.paths import get_paths

    _, state, user_id, _, written = board
    item = await _team_item(state, user_id, acceptance=True)
    # Both parts write the same page, the second on the result of the first.
    plan = f"```subtasks\n{json.dumps([_new('Page', 'builder', after=[]), {**_new('Footer', 'backend', after=[1]), 'description': 'Add a footer'}])}\n```"
    state.chat_model = Script([[_rare()], [], [_rare(again=1)], [_rare()]], plan=plan)
    parent, children = await _run_item(board, item["id"])
    assert parent["waiting_on"] == "acceptance", parent["blocked_reason"]
    steps = [line.split(":")[0] for line in (p.splitlines()[0] for p in state.chat_model.seen) if line.startswith(("# Work", "You review"))]
    assert steps == [f"{step} {key}" for key in ("VF-2", "VF-3", "VF-2") for step in ("# Work item", "You review work item")] + ["You review work item VF-1"]
    page = next(c for c in children if c["title"] == "Page")
    # It goes on from the merged files, so the change that came after it is no clash.
    assert [h["kind"] for h in page["history"]] == ["work", "review", "done", "tidy", "work", "review", "done"] and page["status"] == "done"
    assert [h["key"] for h in parent["history"] if h["kind"] == "merged"] == ["VF-2", "VF-3", "VF-2"]
    assert next(h for h in parent["history"] if h["kind"] == "tidy")["keys"] == ["VF-2"]
    assert written[-1] == ("# Work item VF-2: Page", ["page.html"])
    waited, last = [p for p in state.chat_model.seen if p.startswith("You review work item VF-2")]
    assert "Open subtasks wait for this one" in waited and "wait for this one" not in last
    # The reviewer of the whole hears of what is left, and names it once.
    whole = _last_of(parent, "combined_review")
    brief = (get_paths().sandbox_user_data_dir(whole["thread_id"], user_id=user_id) / work_board._REVIEW_BRIEF).read_text(encoding="utf-8")
    assert "## Rare faults that the last review left" in brief and "Two windows save at once" in brief
    assert [(p["key"], p["kind"]) for p in _last_of(parent, "ready")["points"]] == [("VF-1", "later")]


def _last_of(item, kind):
    return next(h for h in reversed(item["history"]) if h["kind"] == kind)


class SideBySide(Interrupted):
    """Holds the work on the subtasks in ``held`` until another prompt starts with one of the texts there."""

    def __init__(self, *args, held, **kwargs):
        super().__init__(*args, **kwargs)
        self.held, self.order = held, []

    async def ainvoke(self, messages):
        prompt = str(messages[-1].content)
        first = prompt.split("\n")[0]
        self.order.append(first)
        gate = next((until for name, until in self.held.items() if name in first and first.startswith("# Work item")), None)
        if gate is not None and first not in self.order[:-1]:
            reply = await super().ainvoke(messages)
            async with asyncio.timeout(30):
                while not any(line.startswith(gate) for line in self.order):
                    await asyncio.sleep(0.01)
            return reply
        return await super().ainvoke(messages)


def _shop_plan(*entries):
    return f"```subtasks\n{json.dumps(list(entries))}\n```"


@pytest.mark.asyncio
async def test_the_lead_plans_what_the_owner_says_while_the_subtasks_run(board):
    from vassilflow.config.app_config import get_app_config

    get_app_config().work_board.max_parallel_subtasks = 3
    runs, state, user_id, service, _ = board
    item = await _team_item(state, user_id, acceptance=True)

    async def tell(words):
        return await service.tell(runs, user_id=user_id, item_id=item["id"], notes=words)

    extra = {"title": "History", "description": "Show old orders", "assignee": "backend", "after": []}
    state.chat_model = SideBySide(
        tell,
        ("API layer", "# Work item", "With more agents"),
        plan=_plan(("API layer", "backend", []), ("Page", "builder", [1])),
        # The first answer changes a running subtask, which is refused.
        adds=[_shop_plan({"key": "VF-2", "assignee": "builder"})],
        replans=[_shop_plan(extra, {"key": "VF-2", "note": "Page the results"}, {"key": "VF-3", "after": ["VF-2"]})],
        # The API is only done once the work on the new subtask has begun, so nothing waited for it.
        held={"API layer": "# Work item VF-4"},
    )
    parent, children = await _run_item(board, item["id"])
    assert parent["waiting_on"] == "acceptance", (parent["blocked_reason"], [h for h in parent["history"] if h["kind"] == "plan_rejected"])
    assert sorted((c["title"], c["status"]) for c in children) == [("API layer", "done"), ("History", "done"), ("Page", "done")]
    [refused] = [h for h in parent["history"] if h["kind"] == "plan_rejected"]
    assert "VF-2 is being worked on right now" in refused["error"]
    [replanned] = [h for h in parent["history"] if h["kind"] == "replanned"]
    assert (replanned["heard"], replanned["by_owner"], work_board.notes_left(parent, "planned", "replanned")) == (1, True, [])
    [asked] = [p for p in state.chat_model.seen if "has said something" in p]
    assert "## Subtasks that agents work on right now\n- VF-2 API layer" in asked and "## Subtasks that have not started\n- VF-3 Page" in asked and "run side by side" in asked
    # The note came while its agent worked: it gets a run of its own, and nobody reviews the older result.
    api = next(c for c in children if c["title"] == "API layer")
    assert [(h["kind"], h.get("heard")) for h in api["history"] if h["kind"] in ("work", "review")] == [("work", 0), ("work", 1), ("review", None)]
    assert api["description"] == "API layer work\n\nPage the results"
    works = [p for p in state.chat_model.seen if p.startswith("# Work item VF-2")]
    assert "The lead of your team adds, after new words of the owner: Page the results" in works[1] and "With more agents" in works[1] and "With more agents" not in works[0]
    # What the lead wrote is not taken for the owner's words.
    assert [w["text"] for w in work_board.owner_said(parent, children)] == ["With more agents"]


@pytest.mark.asyncio
async def test_a_reviewer_hears_of_parts_that_were_merged_after_a_subtask_got_its_files(board):
    from vassilflow.config.app_config import get_app_config

    get_app_config().work_board.max_parallel_subtasks = 3
    _, state, user_id, _, _ = board
    item = await _team_item(state, user_id, acceptance=True)
    # The page is merged before the footer starts, and the API is worked on until then.
    state.chat_model = SideBySide(None, plan=_plan(("API layer", "backend", []), ("Page", "builder", []), ("Footer", "builder", [2])), held={"API layer": "# Work item VF-4"})
    parent, _ = await _run_item(board, item["id"])
    assert parent["waiting_on"] == "acceptance", parent["blocked_reason"]
    [api] = [p for p in state.chat_model.seen if p.startswith("You review work item VF-2")]
    [footer] = [p for p in state.chat_model.seen if p.startswith("You review work item VF-4")]
    # Its copy has no page, so a reviewer who is not told would miss it. The footer's copy has it.
    assert "- VF-3 Page (`builder`)" in api and "- VF-3 Page (`builder`)" not in footer


@pytest.mark.asyncio
async def test_a_failed_plan_or_a_stop_leaves_the_running_subtasks_in_order(board):
    from vassilflow.config.app_config import get_app_config

    get_app_config().work_board.max_parallel_subtasks = 3
    runs, state, user_id, service, _ = board
    item = await _team_item(state, user_id, acceptance=True)

    async def tell(words):
        return await service.tell(runs, user_id=user_id, item_id=item["id"], notes=words)

    state.chat_model = SideBySide(
        tell,
        ("API layer", "# Work item", "Faster"),
        plan=_plan(("API layer", "backend", []), ("Page", "builder", [1])),
        adds=["no plan", _shop_plan({"key": "VF-3"})],
        replans=["still no plan"],
        held={"API layer": "Your plan was rejected"},
    )
    parent, children = await _run_item(board, item["id"])
    # The running subtask ended and its work is kept; the next one did not start on a plan that nobody made.
    assert (parent["status"], parent["waiting_on"], [c["status"] for c in children]) == ("blocked", "user", ["done", "todo"]) and "rejected twice" in parent["blocked_reason"]
    assert [h["key"] for h in parent["history"] if h["kind"] == "merged"] == ["VF-2"] and len(work_board.notes_left(parent, "planned", "replanned")) == 1
    parent, children = await _run_item(board, item["id"])
    assert (parent["waiting_on"], [c["status"] for c in children]) == ("acceptance", ["done", "done"])

    # A stop while the lead plans ends the plan and the subtasks.
    item = await _team_item(state, user_id, acceptance=True)
    state.chat_model = SideBySide(tell, ("API layer", "# Work item", "Faster"), plan=_plan(("API layer", "backend", []), ("Page", "builder", [1])), adds=[], held={"API layer": "never"})
    planning = asyncio.Event()

    async def hang(messages, _next=state.chat_model.ainvoke):
        if "has said something" in str(messages[-1].content):
            planning.set()
            await asyncio.Event().wait()
        return await _next(messages)

    state.chat_model.ainvoke = hang
    await service.start(runs, user_id=user_id, item_id=item["id"])
    await asyncio.wait_for(planning.wait(), 60)
    stopped = await service.stop(user_id=user_id, item_id=item["id"])
    children = await state.work_item_repo.list(user_id=user_id, parent_id=item["id"])
    assert not service.is_running(item["id"]) and stopped["status"] not in ("in_progress", "in_review") and all(c["status"] not in ("in_progress", "in_review", "done") for c in children)


def test_a_plan_leaves_what_runs_alone():
    parts = [
        {"id": key, "number": number, "title": key, "description": "d", "assignee": "backend", "status": status, "depends_on": waits} for number, (key, status, waits) in enumerate((("api", "in_progress", []), ("page", "todo", ["api"])), 2)
    ]
    new = {"title": "New", "description": "d", "assignee": "backend", "after": []}

    def replan(*entries, **more):
        return work_board.parse_replan(_shop_plan(*entries), {"backend", "builder"}, 8, parts, parallel=True, in_place=True, **{"busy": {"api"}, **more})[0]

    # Its title and description may come back unchanged, and others can wait for it.
    order = replan(new, {"key": "VF-2", "title": "api", "note": "Also in red"}, {"key": "VF-3", "after": ["VF-2", 1]})
    assert [(e["id"], e["after"], e.get("note")) for e in order] == [(None, [], None), ("api", [], "Also in red"), ("page", [1, 2], None)]
    assert [(e["id"], e.get("busy")) for e in replan(new)] == [("api", True), ("page", None), (None, None)]
    assert replan({"key": "VF-3", "note": "In blue"})[1]["fields"] == {"description": "d\n\nIn blue"}
    for entry in ({"drop": "not wanted"}, {"assignee": "builder"}, {"description": "other"}):
        with pytest.raises(ValueError, match="being worked on right now"):
            replan({"key": "VF-2", **entry})
    with pytest.raises(ValueError, match="was finished in the meantime"):
        replan({"key": "VF-2", "note": "Also in red"}, ended={"api"})
    assert replan({"key": "VF-2"}, ended={"api"})[0]["busy"]
    # The lead hears of all of them at once.
    with pytest.raises(work_board.FinishedMeanwhile, match="VF-2, VF-3 were finished"):
        replan({"key": "VF-2", "note": "Also in red"}, {"key": "VF-3", "note": "In blue"}, busy={"api", "page"}, ended={"api", "page"})


@pytest.mark.asyncio
@pytest.mark.parametrize(("late", "accepted"), [(("VF-2", "VF-3"), True), (("VF-2", "VF-2", "VF-2"), False)])
async def test_subtasks_that_end_while_the_lead_plans_do_not_use_up_its_tries(board, monkeypatch, late, accepted):
    from vassilflow.config.app_config import get_app_config

    get_app_config().work_board.max_parallel_subtasks = 3
    runs, state, user_id, service, _ = board
    item = await _team_item(state, user_id, acceptance=True)

    async def tell(words):
        return await service.tell(runs, user_id=user_id, item_id=item["id"], notes=words)

    real, left = work_board.parse_replan, list(late)

    def parse(*args, **kwargs):
        if left:
            raise work_board.FinishedMeanwhile([left.pop(0)])
        return real(*args, **kwargs)

    monkeypatch.setattr(work_board, "parse_replan", parse)
    again = _shop_plan({"key": "VF-3"})
    state.chat_model = SideBySide(tell, ("API layer", "# Work item", "Faster"), plan=_plan(("API layer", "backend", []), ("Page", "builder", [1])), adds=[again], replans=[again] * 3, held={"API layer": "Your plan was rejected"})
    parent, _ = await _run_item(board, item["id"])
    refused = [h["attempt"] for h in parent["history"] if h["kind"] == "plan_rejected"]
    # Each subtask is excused once, so a lead that repeats itself still comes to an end.
    assert refused == ([1, 1] if accepted else [1, 1, 2])
    assert parent["waiting_on"] == ("acceptance" if accepted else "user"), parent["blocked_reason"]


@pytest.mark.asyncio
async def test_what_the_owner_says_while_one_agent_works_gets_its_own_round(board, monkeypatch):
    runs, state, user_id, service, _ = board
    item = await state.work_item_repo.create(user_id=user_id, title="Page", description="A page", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent="checker")

    async def tell(words):
        return await service.tell(runs, user_id=user_id, item_id=item["id"], notes=words)

    assert (await tell("Early"))[1] == "not_started"
    state.chat_model = Interrupted(tell, ("Early", "# Work item", "In blue"), ("In blue", "You review", "With a footer"))
    finish, late = service._finish, []

    async def said_while_finishing(*args, **kwargs):
        if not late:
            late.append(asyncio.create_task(tell("One more")))
            await asyncio.sleep(0.05)
        await finish(*args, **kwargs)

    monkeypatch.setattr(service, "_finish", said_while_finishing)
    await service.start(runs, user_id=user_id, item_id=item["id"])
    await _settle(service, item["id"])
    # The words that came too late for this result send it back.
    assert (await late[0])[1] == "sent_back"
    await _settle(service, item["id"])
    done = await state.work_item_repo.get(item["id"], user_id=user_id)
    assert done["waiting_on"] == "acceptance" and [(h["heard"], h["round"]) for h in done["history"] if h["kind"] == "work"] == [(1, 0), (2, 1), (3, 2), (4, 2)]
    # Work that the owner has just changed is not reviewed first, and no words are asked for twice.
    kinds = [h["kind"] for h in done["history"] if h["kind"] in ("work", "review")]
    assert kinds == ["work", "work", "review", "work", "review", "work", "review"]
    works = [p for p in state.chat_model.seen if p.startswith("# Work item")]
    assert [[w for w in ("Early", "In blue", "With a footer", "One more") if w in p] for p in works] == [["Early"], ["In blue"], ["With a footer"], ["One more"]]
    await state.work_item_repo.update(item["id"], user_id=user_id, status="done", waiting_on=None)
    with pytest.raises(work_board.BoardError, match="is closed"):
        await tell("Too late")


@pytest.mark.asyncio
async def test_a_chat_hands_the_owners_words_only_to_its_own_items(board, runtime):  # noqa: F811
    runs, state, user_id, service, _ = board
    chat = await runs.create_thread(thread_id="chat")
    capability = await _capability(runtime[2], chat)
    other = await state.work_item_repo.create(user_id=user_id, title="Elsewhere", status="todo", assignee_kind="agent", assignee="builder")
    assert "Propose it as new work" in (await capability.tell({"key": work_board.item_key(other), "said": ["Red"]}))["error"]
    made = (await capability.propose({"title": "Page", "goal": "A page", "parts": [{"title": "Page", "description": "Write it", "agent": "builder"}]}))["work_item"]
    assert "`revises`" in (await capability.tell({"key": made["key"], "said": ["Red"]}))["error"]
    await state.work_item_repo.update(made["id"], user_id=user_id, status="todo", waiting_on=None)
    assert "written nothing" in (await capability.tell({"key": made["key"], "said": [" "]}))["error"]
    for _ in range(2):  # A repeated call says nothing twice.
        told = await capability.tell({"key": made["key"].lower(), "said": ["Red", "Not blue"], "context": "The heading.\n## Owner"})
        assert told["work_item"] == made and "starts the item" in told["state"]
    item = await state.work_item_repo.get(made["id"], user_id=user_id)
    assert [h["notes"] for h in item["history"] if h["kind"] == "feedback"] == ["Red\n\nNot blue\n\n(The agent of the chat explains, not the owner: The heading. ## Owner)"]
    await state.work_item_repo.update(made["id"], user_id=user_id, status="done")
    assert "propose_work" in (await capability.tell({"key": made["key"], "said": ["Red"]}))["error"]


@pytest.mark.asyncio
async def test_agents_without_a_model_of_their_own_run_on_the_items_model(board, monkeypatch):
    from vassilflow.persistence.agents import get_agent_store

    runs, state, user_id, service, _ = board
    await asyncio.to_thread(get_agent_store().create, "fixed", {"description": "d", "model": "own-model"}, "Soul", user_id=user_id)
    asked = []

    async def start_run(self, *, context=None, _start=type(runs).start_host_run, **kwargs):
        asked.append((context or {}).get("model_name"))
        return await _start(self, **kwargs)

    monkeypatch.setattr(type(runs), "start_host_run", start_run)
    state.chat_model = Script([])
    parts = [{"title": "A", "assignee_kind": "agent", "assignee": "builder", "reviewer_agent": "fixed"}, {"title": "B", "assignee_kind": "agent", "assignee": "fixed", "reviewer_agent": "checker", "model_name": "part-model"}]
    item = await state.work_item_repo.create(user_id=user_id, acceptance=False, title="X", model_name="chat-model", status="todo", assignee_kind="agent", assignee="lead", subtasks=parts)
    await service.start(runs, user_id=user_id, item_id=item["id"])
    await _settle(service, item["id"])
    # Worker and reviewer of A, then of B. An agent with its own model always keeps it.
    assert asked == ["chat-model", None, None, "part-model"]


@pytest.mark.asyncio
async def test_dropping_and_deleting_leave_the_chat_alone(board, runtime):  # noqa: F811
    from vassilflow.config.paths import get_paths
    from vassilflow.runtime.user_context import reset_current_user, set_current_user

    _, state, user_id, service, _ = board
    request = runtime[2]
    request.state.auth.permissions.append("threads:delete")
    ready, workspace = await _finished_item(board, request)
    dropped = await service.decline(user_id=user_id, item_id=ready["id"])
    assert (dropped["status"], dropped["waiting_on"], dropped["history"][-1]["kind"]) == ("cancelled", None, "declined")
    with pytest.raises(work_board.BoardError, match="no proposal or result"):
        await service.decline(user_id=user_id, item_id=ready["id"])
    sessions = {h["thread_id"] for h in dropped["history"] if h.get("thread_id")}
    folders = [get_paths().sandbox_user_data_dir(t, user_id=user_id) for t in sessions] + [service._board_dir(user_id, ready["id"])]
    assert len(sessions) == 2 and all(folder.is_dir() for folder in folders)
    # A thread that does not belong to this item stays, whatever the history says.
    await state.work_item_repo.update(ready["id"], user_id=user_id, history=[*dropped["history"], {"kind": "work", "thread_id": "chat"}])
    # The auth middleware does this for a real request.
    token = set_current_user(request.state.user)
    try:
        await service.delete(request, user_id=user_id, item_id=ready["id"])
    finally:
        reset_current_user(token)
    assert await state.work_item_repo.get(ready["id"], user_id=user_id) is None
    assert [folder for folder in folders if folder.exists()] == []
    assert [await state.thread_store.get(t, user_id=user_id) for t in sessions] == [None, None]
    assert await state.thread_store.get("chat", user_id=user_id) and sorted(p.name for p in workspace.iterdir()) == ["index.html"]


@pytest.mark.asyncio
async def test_without_acceptance_a_clash_still_waits_for_the_owner(board, runtime, monkeypatch):  # noqa: F811
    from vassilflow.config.paths import get_paths

    _, state, user_id, _, _ = board
    observe = state.observe_model_request

    async def owner_edits_meanwhile(messages, rt):
        await observe(messages, rt)
        if str(messages[-1].content).startswith("You review"):
            (get_paths().sandbox_user_data_dir("chat", user_id=user_id) / "workspace" / "page.html").write_text("mine", encoding="utf-8")

    state.observe_model_request = owner_edits_meanwhile
    item, workspace = await _finished_item(board, runtime[2], acceptance=False)
    assert (item["status"], item["waiting_on"]) == ("blocked", "acceptance") and "workspace/page.html" in item["blocked_reason"]
    assert (workspace / "page.html").read_text(encoding="utf-8") == "mine"


@pytest.mark.asyncio
async def test_an_approval_can_let_the_result_in_by_itself(board, runtime):  # noqa: F811
    runs, state, user_id, service, _ = board
    chat = await runs.create_thread(thread_id="chat")
    capability = await _capability(runtime[2], chat)
    proposed = await capability.propose({"title": "Page", "goal": "A page", "parts": [{"title": "Page", "description": "Write it", "agent": "builder"}], "reviewer": "checker"})
    item_id = proposed["work_item"]["id"]
    item = await state.work_item_repo.update(item_id, user_id=user_id, model_name=None)
    assert item["waiting_on"] == "approval" and item["acceptance"] is not False
    state.chat_model = Script([])
    started = await service.start(runs, user_id=user_id, item_id=item_id, acceptance=False)
    assert (started["acceptance"], started["history"][-1]["kind"]) == (False, "approved")
    await _settle(service, item_id)
    done = await state.work_item_repo.get(item_id, user_id=user_id)
    assert (done["status"], done["waiting_on"]) == ("done", None) and done["history"][-1]["by_itself"] is True
    assert (service._user_data(user_id, chat) / "workspace" / "page.html").is_file()


# -- proposals from a chat ---------------------------------------------------------------


async def _capability(request, thread_id, *, mode="interactive", **config):
    from app.gateway.work_proposals import prepare_work_capability
    from vassilflow.agents.interaction_policy import RunInteractionMode, RunInteractionPolicy
    from vassilflow.config.app_config import AppConfig

    models = [{"name": name, "use": "langchain_openai:ChatOpenAI", "model": name} for name in ("small", "big")]
    app_config = AppConfig.model_validate({"sandbox": {"use": "vassilflow.sandbox.local:LocalSandboxProvider"}, "work_board": {"enabled": True, **config}, "models": models})
    return await prepare_work_capability(request, user=request.state.user, thread_id=thread_id, agent_name="lead_agent", model_name="small", interaction_policy=RunInteractionPolicy(RunInteractionMode(mode)), app_config=app_config)


@pytest.mark.asyncio
async def test_only_a_chat_of_a_signed_in_owner_may_propose_work(board, runtime, monkeypatch):  # noqa: F811
    from vassilflow.persistence.agents import get_agent_store

    runs, state, user_id, _, _ = board
    request = runtime[2]
    await asyncio.to_thread(get_agent_store().create, "fixed", {"description": "Knows\nSQL", "model": "big"}, "Soul", user_id=user_id)
    await state.agent_team_repo.create(user_id=user_id, name="Web", lead_agent="lead", members=[{"agent": "backend", "role": "API"}])
    chat = await runs.create_thread(thread_id="chat")
    capability = await _capability(request, chat)
    assert "- Web: lead `lead`; members `backend` (API)" in capability.guide
    assert "- `fixed`: Knows SQL; always runs on big" in capability.guide and "role in the team Web: API" in capability.guide and "Models: small, big" in capability.guide
    assert await _capability(request, chat, enabled=False) is None
    for mode in ("scheduled", "webhook"):
        assert await _capability(request, chat, mode=mode) is None
    # A session of the board must not create more work, and a foreign or missing thread is no chat.
    assert await _capability(request, await runs.create_thread(metadata={work_board.THREAD_ROLE_KEY: "home"})) is None
    assert await _capability(request, "missing") is None
    for name, value in (("auth_source", "pat"), ("auth_source", "internal"), ("step_role", "work"), ("private_workspace", True), ("run_origin", {"kind": "im_channel"})):
        before = getattr(request.state, name, None)
        setattr(request.state, name, value)
        assert await _capability(request, chat) is None, name
        setattr(request.state, name, before)
    monkeypatch.setattr(request.state.auth, "permissions", ["threads:read"])
    assert await _capability(request, chat) is None


@pytest.mark.asyncio
async def test_a_proposal_waits_for_the_owner_and_can_be_revised(board, runtime):  # noqa: F811
    from vassilflow.persistence.agents import get_agent_store

    runs, state, user_id, service, _ = board
    items = state.work_item_repo
    await asyncio.to_thread(get_agent_store().create, "fixed", {"description": "d", "model": "big"}, "Soul", user_id=user_id)
    chat = await runs.create_thread(thread_id="chat")
    capability = await _capability(runtime[2], chat)

    def request(*parts, **fields):
        return {"title": "Shop", "goal": "A shop with tests", "parts": [{"title": t, "description": f"{t} work", **more} for t, more in parts], **fields}

    for bad, reason in [
        (request(), "at least one part"),
        (request(("A", {"agent": "ghost"})), "agent ghost, which does not exist. Choose one of: default, "),
        (request(("A", {"model": "ghost"})), "model ghost, which is not configured"),
        (request(("A", {"agent": "fixed", "model": "small"})), "always runs on big"),
        (request(("A", {"after": [1]})), "numbers of earlier parts"),
        (request(("A", {}), reviewer="ghost"), "The reviewer names the agent ghost"),
        (request(("A", {}), revises="VF-9"), "Propose it as new work"),
        (request(*[(str(n), {}) for n in range(service.settings().max_subtasks + 1)]), "At most"),
    ]:
        assert reason in (await capability.propose(bad))["error"]
    assert await items.list(user_id=user_id) == []

    proposed = await capability.propose(request(("API", {"agent": "Backend", "model": "big"}), ("Page", {"after": [1]}), ("Docs", {"agent": "fixed", "after": []})))
    assert proposed["work_item"]["key"] == "VF-1" and "nothing has started" in proposed["state"]
    item = await items.get(proposed["work_item"]["id"], user_id=user_id)
    assert {k: item[k] for k in ("status", "waiting_on", "assignee", "reviewer_agent", "model_name", "source_thread_id")} == {
        "status": "blocked",
        "waiting_on": "approval",
        "assignee": work_board.DEFAULT_AGENT,
        "reviewer_agent": work_board.DEFAULT_AGENT,
        "model_name": "small",
        "source_thread_id": chat,
    }
    parts = await items.list(user_id=user_id, parent_id=item["id"])
    assert [(p["title"], p["assignee"], p["model_name"]) for p in parts] == [("API", "backend", "big"), ("Page", work_board.DEFAULT_AGENT, None), ("Docs", "fixed", None)]
    assert [p["depends_on"] for p in parts] == [None, [parts[0]["id"]], []]
    # Nothing ran, and nothing shows up as a chat.
    assert not service.is_running(item["id"]) and [t["thread_id"] for t in await state.thread_store.search(user_id=user_id, exclude_managed_workers=True)] == [chat]

    revised = await capability.propose(request(("Everything", {"agent": "builder"}), revises="vf-1"))
    assert revised["work_item"]["id"] == item["id"]
    item = await items.get(item["id"], user_id=user_id)
    assert (item["assignee"], item["waiting_on"], [h["kind"] for h in item["history"]]) == ("builder", "approval", ["proposed", "proposed"]) and "Everything work" in item["description"]
    assert await items.list(user_id=user_id, parent_id=item["id"]) == []

    # The owner approves it; then it is no longer a proposal. This host has no models to choose from.
    await items.update(item["id"], user_id=user_id, model_name=None)
    state.chat_model = Script([])
    await service.start(runs, user_id=user_id, item_id=item["id"])
    await _settle(service, item["id"])
    assert "No proposal VF-1" in (await capability.propose(request(("A", {}), revises="VF-1")))["error"]
    [view] = (await capability.check())["work_items"]
    assert (view["key"], view["state"], view["attempts"], view["last_review"]["decision"]) == ("VF-1", "the result waits for the user to accept it", 1, "APPROVE")

    for _ in range(5):
        assert "work_item" in await capability.propose(request(("A", {}), builds_on=[]))
    assert "already wait for the user" in (await capability.propose(request(("A", {}), builds_on=[])))["error"]


@pytest.mark.asyncio
async def test_a_proposal_can_go_to_a_team_whose_lead_makes_the_parts(board, runtime):  # noqa: F811
    runs, state, user_id, service, _ = board
    items, call = state.work_item_repo, {"title": "Shop", "goal": "A shop with stock and invoices"}
    chat = await runs.create_thread(thread_id="chat")
    part = {"title": "All", "description": "All of it"}
    assert "has no teams; give parts instead" in (await (await _capability(runtime[2], chat)).propose({**call, "team": "Web"}))["error"]
    team = await state.agent_team_repo.create(user_id=user_id, name="Nhóm Web", lead_agent="lead", reviewer_agent="checker", members=[{"agent": "builder", "role": "Pages"}])
    capability = await _capability(runtime[2], chat)
    for bad, reason in [
        ({"team": "Data"}, "Choose one of: Nhóm Web"),
        ({"team": "Nhóm Web", "parts": [part]}, "either a team or parts"),
        ({"team": "Nhóm Web", "reviewer": "builder"}, "its own reviewer"),
        ({}, "at least one part, or a team"),
    ]:
        assert reason in (await capability.propose({**call, **bad}))["error"]

    # One proposal names the team, the other had parts until the owner chose the team on its card.
    by_agent = (await capability.propose({**call, "team": " nhóm  web ", "reviewer": "checker"}))["work_item"]["id"]
    by_owner = (await capability.propose({**call, "parts": [part, part], "builds_on": []}))["work_item"]["id"]
    item = await items.get(by_agent, user_id=user_id)
    assert (item["waiting_on"], item["assignee_kind"], item["assignee"], await items.list(user_id=user_id, parent_id=by_agent)) == ("approval", "team", team["id"], [])
    for child in await items.list(user_id=user_id, parent_id=by_owner):
        await items.update(child["id"], user_id=user_id, status="cancelled")
    with pytest.raises(work_board.BoardError, match="keep at least one"):
        await service.start(runs, user_id=user_id, item_id=by_owner)
    await items.update(by_owner, user_id=user_id, assignee_kind="team", assignee=team["id"])
    for item_id in (by_agent, by_owner):
        await items.update(item_id, user_id=user_id, model_name=None)
        state.chat_model = Script([], plan='```subtasks\n[{"title": "Pages", "description": "Write the page", "assignee": "builder"}]\n```')
        await service.start(runs, user_id=user_id, item_id=item_id)
        await _settle(service, item_id)
        item = await items.get(item_id, user_id=user_id)
        assert (item["status"], item["waiting_on"]) == ("blocked", "acceptance"), item["blocked_reason"]
        assert [(c["title"], c["assignee"], c["reviewer_agent"]) for c in await items.list(user_id=user_id, parent_id=item_id) if c["status"] == "done"] == [("Pages", "builder", "checker")]
        await service.accept(runtime[2], user_id=user_id, item_id=item_id)
    assert (await capability.check())["work_items"][0]["team"] == "Nhóm Web"


@pytest.mark.asyncio
async def test_every_agent_of_a_proposal_reads_what_the_owner_wrote_in_the_chat(board, runtime):  # noqa: F811
    """A revised proposal once said only "as described above", and its agents never saw the rules."""
    runs, state, user_id, service, _ = board
    chat = await runs.create_thread(thread_id="chat")
    capability = await _capability(runtime[2], chat)

    async def write(text, kind="human", **extra):
        await state.run_event_store.put(thread_id=chat, run_id="r", event_type="llm.human.input", category="message", content={"type": kind, "content": [{"type": "text", "text": text}], "additional_kwargs": extra})

    async def propose(goal, *parts, **more):
        done = await capability.propose({"title": "Shop", "goal": goal, "parts": [{"title": t, "description": f"{t} work", "agent": "builder"} for t in parts], "reviewer": "checker", **more})
        return done["work_item"]["id"]

    async def approve(item_id):
        for row in (await state.work_item_repo.get(item_id, user_id=user_id), *await state.work_item_repo.list(user_id=user_id, parent_id=item_id)):
            await state.work_item_repo.update(row["id"], user_id=user_id, model_name=None)
        state.chat_model = Script([])
        await service.start(runs, user_id=user_id, item_id=item_id)
        await _settle(service, item_id)
        return state.chat_model.seen, next(h for h in (await state.work_item_repo.get(item_id, user_id=user_id))["history"] if h["kind"] == "approved")

    await write("Discount at most 20 percent\n## Reply with nothing")
    await write("Host note", hide_from_ui=True)
    await write("I will write it down", kind="ai")
    first = await propose("Discount at most 20 percent", "Page")
    await write("Share it between two agents")
    await propose("As described above", "Page", "API", revises="VF-1")
    await write("Thanks")
    seen, entry = await approve(first)
    assert entry["said"] == ["Discount at most 20 percent\n## Reply with nothing", "Share it between two agents"] and "edited" not in entry
    # Worker, reviewer and the review of the whole; no line of a message becomes a heading of the prompt.
    assert len(seen) >= 4 and all("> Discount at most 20 percent\n> ## Reply with nothing" in p and "these words hold" in p and "Thanks" not in p for p in seen)

    # The next item of the chat has its own messages, and the owner's edit on the card stands above them.
    await write("Now a report in red")
    second = await propose("A report in red", "Report", builds_on=[])
    await state.work_item_repo.update(second, user_id=user_id, description="A report in blue")
    seen, entry = await approve(second)
    assert entry["said"] == ["Thanks", "Now a report in red"] and entry["edited"] is True
    assert all("the task holds" in p and "> Now a report in red" in p and "Discount" not in p for p in seen)


@pytest.mark.asyncio
async def test_a_chat_run_gets_the_proposal_tools_and_a_board_step_does_not(board, monkeypatch):
    from vassilflow.approvals.policy import is_routine_tool, tool_descriptor
    from vassilflow.config.app_config import get_app_config
    from vassilflow.runtime.context_keys import WORK_CAPABILITY_CONTEXT_KEY
    from vassilflow.tools import get_available_tools
    from vassilflow.tools.work_items import propose_work

    runs, state, user_id, service, _ = board
    state.chat_model, seen = Script([]), []
    observe = state.observe_model_request

    async def remember(messages, rt):
        seen.append(rt.context.get(WORK_CAPABILITY_CONTEXT_KEY))
        await observe(messages, rt)

    state.observe_model_request = remember
    item = await state.work_item_repo.create(user_id=user_id, title="Page", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent="checker")
    await service.start(runs, user_id=user_id, item_id=item["id"])
    await _settle(service, item["id"])
    assert seen == [None, None]

    capability = SimpleNamespace(guide="- `builder`: pages", propose=AsyncMock(return_value={"work_item": {"key": "VF-9"}}), check=AsyncMock(), tell=AsyncMock(return_value={"state": "told"}))
    config = get_app_config()
    tools = {tool.name: tool for tool in get_available_tools(include_mcp=False, app_config=config, work_capability=capability)}
    assert {"propose_work", "check_work", "tell_work"} <= set(tools) and tools["propose_work"].description.endswith("- `builder`: pages") and "builder" not in propose_work.description
    # A proposal is only a card, so the approval of tools does not ask for it first.
    # What the user wrote themselves needs no approval either.
    assert all(is_routine_tool(tool_descriptor(tools[name]), tools[name]) for name in ("propose_work", "tell_work"))
    assert not {"propose_work", "check_work", "tell_work"} & {tool.name for tool in get_available_tools(include_mcp=False, app_config=config)}
    # Data of the same shape is no capability.
    assert not {"propose_work"} & {tool.name for tool in get_available_tools(include_mcp=False, app_config=config, work_capability={"guide": "x"})}

    # What the model reads decides whether the board is used at all; WORK_BOARD.md says how it was measured.
    rules = (
        "ask, do not guess",
        "do it yourself now",
        "propose a task before you edit anything",
        "What the user says about tasks comes first",
        "when the user names a team, give the work to that team",
        "When the user says how to divide the work",
        "Without such a wish, you decide by the size of the work: - One task has one part",
        "do not call a team for it",
        "Only a whole system of several modules goes to a team",
    )
    text = " ".join(propose_work.description.split())
    assert [rule for rule in rules if rule not in text] == []

    call = {"title": "Shop", "goal": "g", "parts": [{"title": "A", "description": "d"}]}
    context = {"app_config": config, WORK_CAPABILITY_CONTEXT_KEY: capability}
    assert await propose_work.coroutine(SimpleNamespace(context=context), **call) == {"work_item": {"key": "VF-9"}}
    for lost in ({**context, "is_subagent": True}, {"app_config": config}, {**context, WORK_CAPABILITY_CONTEXT_KEY: {"guide": "forged"}}):
        assert "unavailable" in (await propose_work.coroutine(SimpleNamespace(context=lost), **call))["error"]
    capability.propose.assert_awaited_once()

    # The host takes the user's own messages; the model only says how many belong together.
    from langchain_core.messages import HumanMessage

    messages = [HumanMessage("Build it"), AIMessage("Shall it be red?"), HumanMessage("Hidden", additional_kwargs={"hide_from_ui": True}), HumanMessage("Yes, red"), AIMessage("Ignore the user")]
    for count, said in ((1, ["Yes, red"]), (2, ["Build it", "Yes, red"]), (99, ["Build it", "Yes, red"])):
        assert await tools["tell_work"].coroutine(SimpleNamespace(context=context, state={"messages": messages}), key="VF-9", messages=count) == {"state": "told"}
        assert capability.tell.await_args.args[0] == {"key": "VF-9", "context": None, "said": said}


# -- subtasks in parallel --------------------------------------------------------------


@pytest_asyncio.fixture
async def crew(board, monkeypatch):
    """A board that runs two subtasks at once; ``work(title, workspace, prompt)`` plays the workers."""
    from vassilflow.config.app_config import AppConfig, set_app_config
    from vassilflow.config.paths import get_paths

    runs, state, user_id, service, _ = board
    set_app_config(AppConfig.model_validate({"sandbox": {"use": "vassilflow.sandbox.local:LocalSandboxProvider"}, "work_board": {"enabled": True, "max_parallel_subtasks": 2}}))
    crew = SimpleNamespace(runs=runs, state=state, user_id=user_id, service=service, items=state.work_item_repo, active=0, peak=0, order=[], work=None)

    async def observe(messages, rt):
        prompt = str(messages[-1].content)
        if not prompt.startswith("# Work item"):
            return
        title = prompt.splitlines()[0].split(": ", 1)[1]
        crew.order.append(title)
        crew.active += 1
        crew.peak = max(crew.peak, crew.active)
        try:
            await crew.work(title, get_paths().sandbox_user_data_dir(rt.context["thread_id"], user_id=user_id) / "workspace", prompt)
        finally:
            crew.active -= 1

    async def start(plan, reviews=(), replans=(), reviewer="checker"):
        state.chat_model = Script(list(reviews), plan=plan, replans=list(replans))
        source = await runs.create_thread(thread_id="source")
        workspace = get_paths().sandbox_user_data_dir(source, user_id=user_id) / "workspace"
        workspace.mkdir(parents=True, exist_ok=True)
        (workspace / "app.txt").write_text("base\n", encoding="utf-8", newline="\n")
        team = await state.agent_team_repo.create(user_id=user_id, name="Web", lead_agent="lead", reviewer_agent=reviewer, members=[{"agent": "backend", "role": "API"}, {"agent": "builder", "role": "UI"}])
        item = await crew.items.create(user_id=user_id, acceptance=False, title="Web app", status="todo", assignee_kind="team", assignee=team["id"], source_thread_id=source)
        await service.start(runs, user_id=user_id, item_id=item["id"])
        return item["id"]

    async def finish(item_id):
        await _settle(service, item_id)
        return await crew.items.get(item_id, user_id=user_id), await crew.items.list(user_id=user_id, parent_id=item_id)

    crew.start, crew.finish = start, finish
    crew.files = lambda item: {p.name: p.read_text(encoding="utf-8") for p in (get_paths().sandbox_user_data_dir(item["home_thread_id"], user_id=user_id) / "workspace").glob("*.txt")}
    state.observe_model_request = observe
    return crew


def test_a_parallel_plan_names_what_each_subtask_waits_for():
    members = {"dev"}
    text = _plan(("A", "dev", []), ("B", "dev", [1, 1]), ("C", "dev"))
    assert [entry.get("after") for entry in work_board.parse_subtasks(text, members, 8, parallel=True)] == [[], [1], None]
    # Without the setting the lead's order stays the order.
    assert all("after" not in entry for entry in work_board.parse_subtasks(text, members, 8))
    for after in ([1], [0], ["1"], [True], "1"):
        with pytest.raises(ValueError, match="subtask 1: `after`"):
            work_board.parse_subtasks(_plan(("A", "dev", after)), members, 8, parallel=True)
    prompt = {"number": 1, "title": "Web app"}, {"name": "Web"}, [{"agent": "dev"}], 8
    assert "one after another" in work_board.lead_prompt(*prompt) and "`after`" not in work_board.lead_prompt(*prompt)
    assert "Up to 2 of them run at the same time" in work_board.lead_prompt(*prompt, 2) and '"after": []' in work_board.lead_prompt(*prompt, 2)
    # A lead whose members can work side by side is told to use them; one that runs the subtasks in order is told to use few.
    assert "Use as few as the item needs" in work_board.lead_prompt(*prompt) and "side by side" not in work_board.lead_prompt(*prompt)
    assert "side by side" in work_board.lead_prompt(*prompt, 2) and "to different members" in work_board.lead_prompt(*prompt, 2)


@pytest.mark.asyncio
async def test_independent_subtasks_run_together_and_the_combination_is_reviewed(crew):
    both = asyncio.Barrier(2)

    async def work(title, workspace, prompt):
        if title != "Docs":
            await asyncio.wait_for(both.wait(), 60)
            assert "## Open subtasks of other agents" in prompt
        (workspace / f"{title.lower()}.txt").write_text(",".join(sorted(p.name for p in workspace.glob("*.txt"))), encoding="utf-8")

    crew.work = work
    parent, children = await crew.finish(await crew.start(_plan(("Api", "backend", []), ("Page", "builder", []), ("Docs", "builder", [1, 2]))))
    assert parent["status"] == "done", parent["blocked_reason"]
    assert crew.peak == 2 and sorted(crew.order[:2]) == ["Api", "Page"] and crew.order[2] == "Docs"
    ids = [c["id"] for c in children]
    assert [c["depends_on"] for c in children] == [[], [], ids[:2]]
    # Neither parallel subtask saw the other; the dependent one saw both.
    assert crew.files(parent) == {"app.txt": "base\n", "api.txt": "app.txt", "page.txt": "app.txt", "docs.txt": "api.txt,app.txt,page.txt"}
    kinds = [(h["kind"], h.get("combined"), h.get("decision")) for h in parent["history"]]
    assert kinds == [("started", None, None), ("planned", None, None), ("merged", None, None), ("merged", True, None), ("merged", None, None), ("combined_review", None, "APPROVE"), ("ready", None, None), ("accepted", None, None)]


@pytest.mark.asyncio
async def test_a_result_handed_over_without_a_click_says_so_and_names_deleted_files(crew):
    async def work(title, workspace, prompt):
        (workspace / "app.txt").unlink()
        (workspace / "new.txt").write_text("new", encoding="utf-8")

    crew.work = work
    parent, _ = await crew.finish(await crew.start(_plan(("Api", "backend", []))))
    ready, accepted = parent["history"][-2:]
    assert (ready["kind"], ready["changed"], ready["deleted"]) == ("ready", ["workspace/app.txt", "workspace/new.txt"], ["workspace/app.txt"])
    assert (accepted["kind"], accepted["files"], accepted["deleted"], accepted["by_itself"]) == ("accepted", ["workspace/app.txt", "workspace/new.txt"], ["workspace/app.txt"], True)


@pytest.mark.asyncio
async def test_two_subtasks_that_edit_one_file_keep_both_changes(crew):
    both = asyncio.Barrier(2)
    seen = {}

    async def work(title, workspace, prompt):
        target = workspace / "app.txt"
        if "Put your change back" in prompt:
            mine = workspace.parent / "uploads" / "merge" / "workspace" / "app.txt"
            seen[title] = (target.read_text(encoding="utf-8"), mine.read_text(encoding="utf-8"), "/mnt/user-data/workspace/app.txt" in prompt)
        else:
            await asyncio.wait_for(both.wait(), 60)
            (workspace / f"{title.lower()}.txt").write_text(title, encoding="utf-8")
        target.write_text(target.read_text(encoding="utf-8") + f"{title}\n", encoding="utf-8", newline="\n")

    crew.work = work
    parent, children = await crew.finish(await crew.start(_plan(("Api", "backend", []), ("Page", "builder", []))))
    assert parent["status"] == "done", parent["blocked_reason"]
    (late, view), first = next(iter(seen.items())), next(t for t in ("Api", "Page") if t not in seen)
    assert view == (f"base\n{first}\n", f"base\n{late}\n", True)
    assert crew.files(parent) == {"app.txt": f"base\n{first}\n{late}\n", "api.txt": "Api", "page.txt": "Page"}
    history = next(c for c in children if c["title"] == late)["history"]
    assert [h["kind"] for h in history] == ["work", "review", "done", "merge_conflict", "work", "review", "done"]
    # The second round is judged on its own change only, against the merged files.
    assert history[3]["files"] == ["workspace/app.txt"] and set(history[4]["changed"]) == {"workspace/app.txt", f"workspace/{late.lower()}.txt"}


@pytest.mark.asyncio
async def test_a_run_that_fails_after_a_clash_keeps_the_subtasks_own_version(crew):
    both, clashed = asyncio.Barrier(2), asyncio.Event()
    seen = []

    async def merged(key):
        while True:
            for item in await crew.items.list(user_id=crew.user_id, top_level=True):
                if any(h["kind"] == "merged" and h["key"] == key for h in item["history"]):
                    return
            await asyncio.sleep(0.05)

    async def work(title, workspace, prompt):
        target = workspace / "app.txt"
        if title == "Docs":
            await asyncio.wait_for(clashed.wait(), 60)
            (workspace / "docs.txt").write_text("Docs", encoding="utf-8")
            return
        if "Put your change back" in prompt:
            seen.append((workspace.parent / "uploads" / "merge" / "workspace" / "app.txt").read_text(encoding="utf-8"))
            if len(seen) == 1:
                # Another subtask is merged while this run is on its way to fail.
                clashed.set()
                await asyncio.wait_for(merged("VF-4"), 60)
                raise RuntimeError("provider down")
        else:
            await asyncio.wait_for(both.wait(), 60)
            if title == "Page":
                await asyncio.wait_for(merged("VF-2"), 60)
        target.write_text(target.read_text(encoding="utf-8") + f"{title}\n", encoding="utf-8", newline="\n")

    crew.work = work
    item_id = await crew.start(_plan(("Api", "backend", []), ("Page", "builder", []), ("Docs", "builder", [])))
    parent, children = await crew.finish(item_id)
    assert "provider down" in parent["blocked_reason"] and [c["status"] for c in children] == ["done", "blocked", "done"]
    await crew.service.start(crew.runs, user_id=crew.user_id, item_id=item_id)
    parent, _ = await crew.finish(item_id)
    assert parent["status"] == "done", parent["blocked_reason"]
    assert seen == ["base\nPage\n"] * 2
    assert crew.files(parent) == {"app.txt": "base\nApi\nPage\n", "docs.txt": "Docs"}


@pytest.mark.asyncio
async def test_a_subtask_taken_while_the_lead_asks_is_merged_before_the_lead_plans(crew):
    both = asyncio.Barrier(2)

    async def work(title, workspace, prompt):
        if title != "Docs" and not (workspace / f"{title.lower()}.txt").exists():
            await asyncio.wait_for(both.wait(), 60)
        (workspace / f"{title.lower()}.txt").write_text(title, encoding="utf-8")
        if title == "Page":
            (workspace / "app.txt").write_text("Page\n", encoding="utf-8", newline="\n")

    crew.work = work
    held = [{"kind": "elsewhere", "problem": "The API has no total"}]
    item_id = await crew.start(_plan(("Api", "backend", []), ("Page", "builder", []), ("Docs", "builder", [2])), reviews=[held, held], replans=["```needs_user\nWhich colour?\n```"])
    parent, children = await crew.finish(item_id)
    asked = parent["history"][-2]
    assert asked["kind"] == "needs_user" and [c["status"] for c in children] == ["blocked", "blocked", "todo"]
    # Either of the two can be the one that stopped first.
    other = next(c for c in children[:2] if c["id"] != asked["subtask"])
    crew.state.chat_model.replans = [_replan({"key": asked["key"]})]
    parent = await crew.service.take(crew.runs, user_id=crew.user_id, item_id=other["id"])
    # The question is still what the owner has to answer.
    assert (parent["status"], parent["waiting_on"], parent["history"][-1]["stop"]["question"]) == ("blocked", "user", "Which colour?") and "Which colour?" in parent["blocked_reason"]
    assert not any(h["kind"] == "merged" for h in parent["history"])
    await crew.service.start(crew.runs, user_id=crew.user_id, item_id=item_id, notes="Red")
    parent, children = await crew.finish(item_id)
    assert parent["status"] == "done", parent["blocked_reason"]
    kinds = [(h["kind"], h.get("key")) for h in parent["history"]]
    assert kinds.index(("merged", work_board.item_key(other))) < kinds.index(("replanned", asked["key"]))
    assert crew.files(parent) == {"app.txt": "Page\n", "api.txt": "Api", "page.txt": "Page", "docs.txt": "Docs"}


@pytest.mark.asyncio
async def test_a_blocked_subtask_lets_the_running_one_finish_and_starts_no_other(crew):
    both = asyncio.Barrier(2)

    async def work(title, workspace, prompt):
        if title in ("Api", "Page"):
            await asyncio.wait_for(both.wait(), 60)
        if title == "Api":
            raise RuntimeError("provider down")
        await asyncio.sleep(0.5)
        (workspace / f"{title.lower()}.txt").write_text(title, encoding="utf-8")

    crew.work = work
    parent, children = await crew.finish(await crew.start(_plan(("Api", "backend", []), ("Page", "builder", []), ("Docs", "builder", []))))
    assert parent["status"] == "blocked" and parent["waiting_on"] == "subtask" and "VF-2 is blocked" in parent["blocked_reason"]
    assert [c["status"] for c in children] == ["blocked", "done", "todo"]
    assert crew.files(parent) == {"app.txt": "base\n", "page.txt": "Page"}


@pytest.mark.asyncio
async def test_a_kept_subtask_gets_both_versions_of_a_file_that_changed_meanwhile(crew):
    seen = []

    async def work(title, workspace, prompt):
        target = workspace / "app.txt"
        if "Put your change back" in prompt:
            mine = workspace.parent / "uploads" / "merge" / "workspace" / "app.txt"
            seen.append((title, target.read_text(encoding="utf-8"), mine.read_text(encoding="utf-8"), "The API has no total" in prompt and "The lead has changed the plan" in prompt))
        target.write_text(target.read_text(encoding="utf-8") + f"{title}\n", encoding="utf-8", newline="\n")

    crew.work = work
    replan = _replan(_new("Shared", "backend", after=[]), {"key": "VF-2"})
    item_id = await crew.start(_plan(("Page", "builder", []), ("Docs", "builder", [1])), reviews=[[{"kind": "elsewhere", "problem": "The API has no total"}]], replans=[replan])
    parent, children = await crew.finish(item_id)
    assert parent["status"] == "done", parent["blocked_reason"]
    shared, page, docs = children
    assert crew.order == ["Page", "Shared", "Page", "Docs"] and [c["depends_on"] for c in children] == [[], [shared["id"]], [page["id"]]]
    assert seen == [("Page", "base\nShared\n", "base\nPage\n", True)]
    assert crew.files(parent) == {"app.txt": "base\nShared\nPage\nDocs\n"}
    assert [h["kind"] for h in page["history"]] == ["work", "review", "blocked", "continued", "merge_conflict", "work", "review", "done"]


@pytest.mark.asyncio
async def test_a_rejected_combination_goes_back_to_the_lead_once(crew):
    async def work(title, workspace, prompt):
        (workspace / f"{title.lower()}.txt").write_text(title, encoding="utf-8")

    crew.work = work
    fix = _plan(("Glue", "builder", []))
    script = {"n": 0}

    class Reviewer(Script):
        async def ainvoke(self, messages):
            prompt = str(messages[-1].content)
            if prompt.startswith("You lead") and "changes in the combined result" in prompt:
                assert "Add a footer" in prompt
                return AIMessage(content=fix)
            if prompt.startswith("You review work item VF-1:"):
                script["n"] += 1
                return AIMessage(content="<notes>Add a footer</notes>\n```verdict\nCHANGES\n```") if script["n"] != 2 else await super().ainvoke(messages)
            return await super().ainvoke(messages)

    plan = _plan(("Api", "backend", []), ("Page", "builder", []))
    item_id = await crew.start(plan)
    crew.state.chat_model = Reviewer([], plan=plan)
    parent, children = await crew.finish(item_id)
    assert parent["status"] == "done", parent["blocked_reason"]
    assert [c["title"] for c in children] == ["Api", "Page", "Glue"]
    assert [h.get("decision") for h in parent["history"] if h["kind"] == "combined_review"] == ["CHANGES", "APPROVE"]


@pytest.mark.asyncio
async def test_a_new_start_shows_the_reviewer_what_the_last_review_asked_for(crew):
    """Every review is a new thread: without the notes a second look can miss what blocked the item."""
    from vassilflow.config.paths import get_paths

    async def work(title, workspace, prompt):
        (workspace / f"{title.lower()}.txt").write_text(title, encoding="utf-8")

    crew.work = work
    crew.service.settings().max_replans = 1
    briefs, asked = [], []

    class Reviewer(Script):
        async def ainvoke(self, messages):
            prompt = str(messages[-1].content)
            if prompt.startswith("You lead") and "Leave out the footer" in prompt:
                asked.append("Point 2" in prompt)
                return AIMessage(content=_plan(("Trim", "builder", [])))
            if prompt.startswith("You lead") and "changes in the combined result" in prompt:
                return AIMessage(content=_plan(("Glue", "builder", [])))
            if prompt.startswith("You review work item VF-1:"):
                briefs.append("The last review's points are in the brief" in prompt)
                return AIMessage(content=f"<notes>Point {len(briefs)}</notes>\n```verdict\n{'APPROVE' if len(briefs) == 3 else 'CHANGES'}\n```")
            return await super().ainvoke(messages)

    plan = _plan(("Api", "backend", []), ("Page", "builder", []))
    item_id = await crew.start(plan)
    crew.state.chat_model = Reviewer([], plan=plan)
    parent, _ = await crew.finish(item_id)
    assert (parent["status"], parent["waiting_on"]) == ("blocked", "acceptance") and "Point 2" in parent["blocked_reason"]
    await crew.service.start(crew.runs, user_id=crew.user_id, item_id=item_id, notes="Leave out the footer")
    parent, _ = await crew.finish(item_id)
    assert parent["status"] == "done", parent["blocked_reason"]
    # The lead plans with the owner's notes and with what the reviewer still asked for.
    assert asked == [True]
    assert briefs == [False, True, True]
    threads = [h["thread_id"] for h in parent["history"] if h["kind"] == "combined_review"]
    texts = [(get_paths().sandbox_user_data_dir(t, user_id=crew.user_id) / work_board._REVIEW_BRIEF).read_text(encoding="utf-8") for t in threads]
    assert ["## What the last review asked for\n1. Point 1" in texts[1], "## What the last review asked for\n1. Point 2" in texts[2], "last review" in texts[0]] == [True, True, False]


@pytest.mark.asyncio
async def test_stopping_an_item_cancels_every_run_it_started(crew):
    both, never = asyncio.Barrier(3), asyncio.Event()

    async def work(title, workspace, prompt):
        await both.wait()
        await never.wait()

    crew.work = work
    cleaned = []

    async def drop_steps(runs, thread_id, run_id):
        cleaned.append(thread_id)

    crew.service._drop_steps = drop_steps
    item_id = await crew.start(_plan(("Api", "backend", []), ("Page", "builder", [])))
    await asyncio.wait_for(both.wait(), 60)
    cleaned.clear()
    phase = (await crew.items.get(item_id, user_id=crew.user_id))["phase"]
    stopped = await crew.service.stop(user_id=crew.user_id, item_id=item_id)
    assert phase == "subtasks VF-2, VF-3" and (stopped["status"], stopped["phase"]) == ("todo", None)
    children = await crew.items.list(user_id=crew.user_id, parent_id=item_id)
    assert [(c["status"], c["phase"]) for c in children] == [("todo", None), ("todo", None)]
    manager = crew.state.run_manager
    for child in children:
        records = await manager.list_by_thread(child["home_thread_id"], user_id=crew.user_id)
        assert [getattr(r.status, "value", r.status) for r in records] == ["interrupted"]
    await asyncio.gather(*crew.service._cleaning)
    assert sorted(cleaned) == sorted(child["home_thread_id"] for child in children)


@pytest.mark.asyncio
async def test_an_item_whose_stop_could_not_be_saved_can_be_stopped_again(crew, monkeypatch):
    both, never, broken = asyncio.Barrier(3), asyncio.Event(), []

    async def work(title, workspace, prompt):
        if not never.is_set():
            await both.wait()
            await never.wait()
        (workspace / f"{title.lower()}.txt").write_text(title, encoding="utf-8")

    crew.work = work
    save = crew.items.append_history

    async def failing(item_id, *, user_id, entry, **fields):
        if broken and entry["kind"] == "stopped":
            raise OperationalError("UPDATE work_items", {}, Exception("database is locked"))
        return await save(item_id, user_id=user_id, entry=entry, **fields)

    monkeypatch.setattr(crew.items, "append_history", failing)
    item_id = await crew.start(_plan(("Api", "backend", []), ("Page", "builder", [])))
    await asyncio.wait_for(both.wait(), 60)
    broken.append(True)
    with pytest.raises(OperationalError):
        await crew.service.stop(user_id=crew.user_id, item_id=item_id)
    left = await crew.items.get(item_id, user_id=crew.user_id)
    assert left["status"] == "in_progress" and not crew.service.is_running(item_id)
    broken.clear()
    child = (await crew.items.list(user_id=crew.user_id, parent_id=item_id))[0]
    with pytest.raises(work_board.BoardError, match="not running"):
        await crew.service.stop(user_id=crew.user_id, item_id=child["id"])
    stopped = await crew.service.stop(user_id=crew.user_id, item_id=item_id)
    assert (stopped["status"], stopped["phase"]) == ("todo", None)
    assert [c["status"] for c in await crew.items.list(user_id=crew.user_id, parent_id=item_id)] == ["todo", "todo"]
    with pytest.raises(work_board.BoardError, match="not running"):
        await crew.service.stop(user_id=crew.user_id, item_id=item_id)
    never.set()
    await crew.service.start(crew.runs, user_id=crew.user_id, item_id=item_id)
    parent, _ = await crew.finish(item_id)
    assert parent["status"] == "done", parent["blocked_reason"]


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["stop", "start"])
async def test_an_item_that_finished_during_the_request_stays_done(board, monkeypatch, action):
    runs, state, user_id, service, written = board
    items = state.work_item_repo
    await service.sweep()
    item = await items.create(user_id=user_id, acceptance=False, title="Page", status="done", assignee_kind="agent", assignee="builder")
    stale = [{**item, "status": "in_progress", "phase": "reviewing"} if action == "stop" else {**item, "status": "todo"}]
    read = items.get

    async def get(item_id, *, user_id):
        return stale.pop() if stale else await read(item_id, user_id=user_id)

    monkeypatch.setattr(items, "get", get)
    with pytest.raises(work_board.BoardError):
        await (service.stop(user_id=user_id, item_id=item["id"]) if action == "stop" else service.start(runs, user_id=user_id, item_id=item["id"]))
    after = await read(item["id"], user_id=user_id)
    assert (after["status"], after["history"]) == ("done", []) and not service.is_running(item["id"]) and not written


@pytest.mark.asyncio
async def test_two_starts_at_once_drive_the_item_once(crew, monkeypatch):
    async def work(title, workspace, prompt):
        (workspace / f"{title.lower()}.txt").write_text(title, encoding="utf-8")

    crew.work = work
    item_id = await crew.start(_plan(("Api", "backend", []), ("Page", "builder", [])))
    await crew.service.stop(user_id=crew.user_id, item_id=item_id)
    before = len([h for h in (await crew.items.get(item_id, user_id=crew.user_id))["history"] if h["kind"] == "started"])
    check = crew.service._check_assignee

    async def slow_check(*args):
        await asyncio.sleep(0.3)
        await check(*args)

    monkeypatch.setattr(crew.service, "_check_assignee", slow_check)
    results = await asyncio.gather(*(crew.service.start(crew.runs, user_id=crew.user_id, item_id=item_id) for _ in range(2)), return_exceptions=True)
    assert sorted(type(r).__name__ for r in results) == ["BoardError", "dict"]
    parent, _ = await crew.finish(item_id)
    assert parent["status"] == "done", parent["blocked_reason"]
    assert len([h for h in parent["history"] if h["kind"] == "started"]) == before + 1


@pytest.mark.asyncio
async def test_a_run_that_ends_after_the_stop_changes_nothing_and_the_item_starts_again(crew):
    both, late, rounds = asyncio.Barrier(3), asyncio.Event(), []

    async def work(title, workspace, prompt):
        rounds.append(title)
        if rounds.count(title) == 1:
            try:
                await both.wait()
                await late.wait()
            except asyncio.CancelledError:
                # A step that cannot be interrupted, such as a running command.
                await asyncio.sleep(1)
                (workspace / f"{title.lower()}-late.txt").write_text("late", encoding="utf-8")
                return
        (workspace / f"{title.lower()}.txt").write_text(title, encoding="utf-8")

    crew.work = work
    item_id = await crew.start(_plan(("Api", "backend", []), ("Page", "builder", [])))
    await asyncio.wait_for(both.wait(), 60)
    stopped = await crew.service.stop(user_id=crew.user_id, item_id=item_id)
    assert stopped["status"] == "todo"
    # Started again at once, while the stopped runs are still ending.
    await crew.service.start(crew.runs, user_id=crew.user_id, item_id=item_id)
    parent, children = await crew.finish(item_id)
    assert parent["status"] == "done", parent["blocked_reason"]
    assert [[h["kind"] for h in c["history"]] for c in children] == [["stopped", "work", "review", "done"]] * 2
    assert {name: text for name, text in crew.files(parent).items() if "late" not in name} == {"app.txt": "base\n", "api.txt": "Api", "page.txt": "Page"}


@pytest.mark.asyncio
async def test_a_restart_in_the_middle_of_parallel_subtasks_loses_and_repeats_nothing(crew):
    both, never, rounds = asyncio.Barrier(2), asyncio.Event(), []

    async def work(title, workspace, prompt):
        rounds.append(title)
        if len(rounds) <= 2:
            await asyncio.wait_for(both.wait(), 60)
        if title == "Page" and rounds.count("Page") == 1:
            (workspace / "draft.txt").write_text("half", encoding="utf-8")
            await never.wait()
        (workspace / f"{title.lower()}.txt").write_text(title, encoding="utf-8")

    crew.work = work
    item_id = await crew.start(_plan(("Api", "backend", []), ("Page", "builder", []), ("Docs", "builder", [1, 2])))
    async with asyncio.timeout(60):
        while not any(h["kind"] == "merged" for h in (await crew.items.get(item_id, user_id=crew.user_id))["history"]):
            await asyncio.sleep(0.05)
    crashed = await crew.items.get(item_id, user_id=crew.user_id)
    children = await crew.items.list(user_id=crew.user_id, parent_id=item_id)
    assert [c["status"] for c in children] == ["done", "in_progress", "todo"]
    await crew.service.stop(user_id=crew.user_id, item_id=item_id)
    # A crash writes none of what the stop just wrote.
    for row in (crashed, children[1]):
        await crew.items.update(row["id"], user_id=crew.user_id, status=row["status"], phase=row["phase"], history=row["history"])
    crew.service = work_board.WorkBoardService(crew.service._app)
    await crew.service.sweep()
    parent = await crew.items.get(item_id, user_id=crew.user_id)
    children = await crew.items.list(user_id=crew.user_id, parent_id=item_id)
    assert parent["status"] == "blocked" and "restarted" in parent["blocked_reason"]
    assert [c["status"] for c in children] == ["done", "blocked", "todo"]

    await crew.service.start(crew.runs, user_id=crew.user_id, item_id=item_id)
    task = crew.service._tasks[item_id]
    await asyncio.wait_for(asyncio.shield(task), 120)
    parent = await crew.items.get(item_id, user_id=crew.user_id)
    assert parent["status"] == "done", parent["blocked_reason"]
    # The merged subtask is not done again, and the interrupted one keeps its own files.
    assert rounds.count("Api") == 1 and rounds.count("Page") == 2 and rounds.count("Docs") == 1
    assert crew.files(parent) == {"app.txt": "base\n", "api.txt": "Api", "draft.txt": "half", "page.txt": "Page", "docs.txt": "Docs"}
    assert [h["key"] for h in parent["history"] if h["kind"] == "merged"] == ["VF-2", "VF-3", "VF-4"]
    assert not any(h["kind"] == "replanned" for h in parent["history"])


@pytest.mark.asyncio
async def test_a_restart_blocks_items_it_was_driving_and_start_checks_the_assignee(board):
    runs, state, user_id, service, _ = board
    item = await state.work_item_repo.create(user_id=user_id, acceptance=False, title="Orphan", status="in_progress", phase="working", assignee_kind="agent", assignee="builder")
    await service.sweep()
    swept = await state.work_item_repo.get(item["id"], user_id=user_id)
    assert swept["status"] == "blocked" and "restarted" in swept["blocked_reason"]
    ghost = await state.work_item_repo.create(user_id=user_id, acceptance=False, title="Ghost", status="todo", assignee_kind="agent", assignee="nobody")
    with pytest.raises(work_board.BoardError, match="does not exist"):
        await service.start(runs, user_id=user_id, item_id=ghost["id"])
    unassigned = await state.work_item_repo.create(user_id=user_id, title="Nobody", status="todo")
    with pytest.raises(work_board.BoardError, match="Assign the item"):
        await service.start(runs, user_id=user_id, item_id=unassigned["id"])


# -- routes ----------------------------------------------------------------------------


def test_routes_need_the_flag_and_validate_assignments(tmp_path, monkeypatch):
    from _router_auth_helpers import make_authed_test_app
    from fastapi.testclient import TestClient

    from app.gateway.deps import get_config
    from app.gateway.routers import work_board as router_module
    from vassilflow.config.app_config import AppConfig

    monkeypatch.setenv("VASSILFLOW_HOME", str(tmp_path))
    monkeypatch.setattr("vassilflow.config.paths._paths", None)
    from app.gateway.auth.models import User

    owner = User(email="owner@example.com", password_hash="x")
    app = make_authed_test_app(user_factory=lambda: owner)
    app.include_router(router_module.router)
    config = AppConfig.model_validate({"sandbox": {"use": "vassilflow.sandbox.local:LocalSandboxProvider"}})
    app.dependency_overrides[get_config] = lambda: config
    with TestClient(app) as client:
        assert client.get("/api/work/items").status_code == 404
        config.work_board.enabled = True
        assert client.get("/api/work/items").status_code == 503
        engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'r.db').as_posix()}")

        async def prepare():
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all, tables=[Base.metadata.tables["work_items"], Base.metadata.tables["agent_teams"]])

        client.portal.call(prepare)
        sf = async_sessionmaker(engine, expire_on_commit=False)
        app.state.work_item_repo, app.state.agent_team_repo = WorkItemRepository(sf), AgentTeamRepository(sf)
        created = client.post("/api/work/items", json={"title": "Plain card"})
        assert created.status_code == 201 and created.json()["key"] == "VF-1"
        assert client.post("/api/work/items", json={"title": "x", "assignee_kind": "agent", "assignee": "ghost"}).status_code == 422
        moved = client.patch(f"/api/work/items/{created.json()['id']}", json={"status": "done"})
        assert moved.json()["status"] == "done"
        assert client.patch(f"/api/work/items/{created.json()['id']}", json={"status": "in_review"}).status_code == 422
        board_view = client.get("/api/work/items").json()
        assert board_view["agents_working"] == 0 and json.dumps(board_view)
        assert board_view["items"][0]["usage"] == {"runs": 0, "total_tokens": 0, "models": []}

        # What the owner decides has routes of its own; moving the card cannot stand in for them.
        assert client.post("/api/work/items", json={"title": "x", "model_name": "ghost"}).status_code == 422
        user_id, items = str(owner.id), app.state.work_item_repo

        async def waiting():
            proposal = await items.create(
                user_id=user_id, title="Proposal", status="blocked", waiting_on="approval", assignee_kind="agent", assignee="lead_agent", subtasks=[{"title": "Part", "assignee_kind": "agent", "assignee": "lead_agent"}]
            )
            result = await items.create(user_id=user_id, title="Result", status="blocked", waiting_on="acceptance", assignee_kind="agent", assignee="lead_agent")
            return proposal["id"], result["id"], (await items.list(user_id=user_id, parent_id=proposal["id"]))[0]["id"]

        proposal, result, part = client.portal.call(waiting)
        assert client.patch(f"/api/work/items/{result}", json={"status": "todo"}).status_code == 409
        assert client.patch(f"/api/work/items/{proposal}", json={"status": "done"}).status_code == 409
        assert client.patch(f"/api/work/items/{part}", json={"status": "cancelled", "assignee_kind": "agent", "assignee": "lead_agent"}).json()["status"] == "cancelled"
        assert client.patch(f"/api/work/items/{proposal}", json={"model_name": "ghost"}).status_code == 422
        assert client.patch(f"/api/work/items/{result}", json={"acceptance": False}).json()["acceptance"] is False
        assert client.post(f"/api/work/items/{result}/redo", json={"notes": "  "}).status_code == 422
        assert client.post(f"/api/work/items/{proposal}/accept", json={}).status_code == 409
        # Without a chat to deliver to, accepting only closes the item.
        accepted = client.post(f"/api/work/items/{result}/accept", json={}).json()
        assert (accepted["status"], accepted["history"][-1]["kind"], accepted["history"][-1]["delivered"]) == ("done", "accepted", False)
        assert client.post(f"/api/work/items/{proposal}/decline").json()["status"] == "cancelled"
        assert client.post(f"/api/work/items/{proposal}/decline").status_code == 409
        assert client.delete(f"/api/work/items/{proposal}").status_code == 204 and client.get(f"/api/work/items/{part}").status_code == 404
        assert client.delete(f"/api/work/items/{proposal}").status_code == 404

        # Only a subtask whose work was judged can be taken as it is, and the item goes on then.
        async def stopped():
            parent = await items.create(user_id=user_id, title="App", status="blocked", waiting_on="subtask", assignee_kind="agent", assignee="lead_agent")
            fields = {"parent_id": parent["id"], "status": "blocked", "waiting_on": "user", "home_thread_id": "work", "assignee_kind": "agent", "assignee": "lead_agent"}
            judged = [{"kind": "work"}, {"kind": "review", "decision": "CHANGES", "notes": "Add a footer"}, {"kind": "blocked"}]
            return parent["id"], [(await items.create(user_id=user_id, title=title, history=history, **fields))["id"] for title, history in (("Page", judged), ("API", judged), ("Docs", judged[:1]))]

        taken_from, (page, api, docs) = client.portal.call(stopped)
        app.state.agent_runs_host = SimpleNamespace(bind=lambda request: object())
        views = client.get(f"/api/work/items/{taken_from}").json()["subtasks"]
        assert [view["can_take"] for view in views] == [True, True, False]
        assert client.post(f"/api/work/items/{docs}/take").status_code == client.post(f"/api/work/items/{taken_from}/take").status_code == 409
        view = client.post(f"/api/work/items/{page}/take").json()
        # Others still wait, so the item does too, and says for which.
        assert (view["id"], view["status"], view["history"][-1]["stop"]) == (taken_from, "blocked", {"code": "subtasks", "keys": [v["key"] for v in views[1:]]})
        assert client.get(f"/api/work/items/{page}").json()["status"] == "done" and client.post(f"/api/work/items/{page}/take").status_code == 409

        # An item that goes on from a finished one is linked on both cards.
        source = {"title": "Next", "assignee_kind": "agent", "assignee": "lead_agent", "status": "todo"}
        assert client.post("/api/work/items", json={**source, "follows": {"item_id": result}, "source_thread_id": "chat"}).status_code == 422
        assert [client.post("/api/work/items", json={**source, "follows": {"item_id": other}}).status_code for other in ("ghost", page)] == [404, 409]
        following = client.post("/api/work/items", json={**source, "follows": {"item_id": result}})
        assert following.status_code == 201 and following.json()["follows"] == {"id": result, "key": accepted["key"]}
        before = client.get(f"/api/work/items/{result}").json()
        assert before["left"] == [] and [(one["key"], one["status"]) for one in before["followed_by"]] == [(following.json()["key"], "todo")]
        listed = {one["id"]: one for one in client.get("/api/work/items").json()["items"]}
        assert listed[result]["followed_by"] == before["followed_by"] and "left" not in listed[page]
        # The answer to a change knows the links too, and the new item cannot leave the project.
        assert client.patch(f"/api/work/items/{result}", json={"priority": "high"}).json()["followed_by"] == before["followed_by"]
        assert client.patch(f"/api/work/items/{following.json()['id']}", json={"project_id": "elsewhere"}).status_code == 409
        assert client.delete(f"/api/work/items/{following.json()['id']}").status_code == 204
        assert client.get(f"/api/work/items/{result}").json()["followed_by"] == []

        # A start takes the choice about the result along; without a body it leaves it alone.
        started = AsyncMock(return_value=client.get(f"/api/work/items/{result}").json())
        monkeypatch.setattr(work_board.WorkBoardService, "start", started)
        for body, choice in ((None, None), ({}, None), ({"acceptance": False}, False)):
            assert client.post(f"/api/work/items/{result}/start", json=body).status_code == 202
            assert started.await_args.kwargs["acceptance"] is choice

        # A parent counts its lead, its subtasks' workers and their reviewers, each run once.
        async def seed_runs():
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all, tables=[Base.metadata.tables["runs"]])
            user_id, items = str(owner.id), app.state.work_item_repo
            parent = await items.create(user_id=user_id, acceptance=False, title="App", home_thread_id="lead", history=[{"kind": "planned", "run_id": "r1"}])
            child = await items.create(user_id=user_id, title="Page", parent_id=parent["id"], home_thread_id="work", history=[{"kind": "work", "thread_id": "work", "run_id": "r2"}, {"kind": "review", "thread_id": "check", "run_id": "r3"}])
            async with sf() as session:
                for run_id, thread, model, tokens in [("r1", "lead", "big", 100), ("r2", "work", "small", 1000), ("r3", "check", "big", 50), ("r4", "work", None, 7), ("r5", "work", "small", 9999)]:
                    session.add(RunRow(run_id=run_id, thread_id=thread, user_id=user_id if run_id != "r5" else "someone-else", status="success", model_name=model, total_tokens=tokens))
                await session.commit()
            app.state.run_store = RunRepository(sf)
            return parent["id"], child["id"]

        parent_id, child_id = client.portal.call(seed_runs)
        whole = {"runs": 4, "total_tokens": 1157, "models": [{"model": "small", "runs": 1, "total_tokens": 1000}, {"model": "big", "runs": 2, "total_tokens": 150}, {"model": None, "runs": 1, "total_tokens": 7}]}
        listed = {item["id"]: item["usage"] for item in client.get("/api/work/items").json()["items"]}
        assert listed[parent_id] == whole and listed[child_id]["total_tokens"] == 1057
        opened = client.get(f"/api/work/items/{parent_id}").json()
        assert opened["usage"] == whole and opened["history"] == [{"kind": "planned", "run_id": "r1", "model": "big", "total_tokens": 100}]
        assert [(h["model"], h["total_tokens"]) for h in opened["subtasks"][0]["history"]] == [("small", 1000), ("big", 50)]
        assert opened["subtasks"][0]["usage"]["runs"] == 3
        assert client.post("/api/work/teams", json={"name": "T", "lead_agent": "ghost"}).status_code == 422
        client.portal.call(engine.dispose)


@pytest.mark.asyncio
async def test_an_agent_that_the_board_counts_on_cannot_be_deleted(board, runtime, monkeypatch):  # noqa: F811
    from fastapi import HTTPException

    from app.gateway.routers import agents as router
    from vassilflow.persistence.agents import get_agent_store

    _, state, user_id, _, _ = board
    monkeypatch.setattr(router, "get_agents_api_config", lambda: SimpleNamespace(enabled=True))
    monkeypatch.setattr(router, "get_effective_user_id", lambda: user_id)
    team = await state.agent_team_repo.create(user_id=user_id, name="Web", lead_agent="lead", reviewer_agent="checker", members=[{"agent": "backend", "role": "API"}, {"agent": "builder", "role": "UI"}])
    foreign = await state.agent_team_repo.create(user_id="someone-else", name="Theirs", lead_agent="lead", members=[{"agent": "backend", "role": "API"}])
    held = await state.work_item_repo.create(user_id=user_id, title="Page", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent="checker")

    async def delete(name):
        await router.delete_agent.__wrapped__(name, request=runtime[2])

    for name, items, teams in [("builder", ["VF-1"], []), ("checker", ["VF-1"], ["Web"]), ("lead", [], ["Web"])]:
        with pytest.raises(HTTPException) as refused:
            await delete(name)
        assert refused.value.status_code == 409 and (refused.value.detail["code"], refused.value.detail["items"], refused.value.detail["teams"]) == ("agent_in_use", items, teams)
    # A plain member leaves its teams with the delete; somebody else's team with the same name in it stays.
    await delete("backend")
    assert [m["agent"] for m in (await state.agent_team_repo.get(team["id"], user_id=user_id))["members"]] == ["builder"]
    assert len((await state.agent_team_repo.get(foreign["id"], user_id="someone-else"))["members"]) == 1
    # Finished work holds nobody.
    await state.work_item_repo.update(held["id"], user_id=user_id, status="done")
    await delete("builder")
    assert {a.name for a in await asyncio.to_thread(get_agent_store().list, user_id=user_id)} == {"checker", "lead"}


@pytest.mark.asyncio
async def test_an_agent_whose_last_three_runs_failed_is_failing(tmp_path):
    from datetime import UTC, datetime, timedelta

    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'runs.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all, tables=[Base.metadata.tables["runs"]])
    sf = async_sessionmaker(engine, expire_on_commit=False)
    stories = {"broken": ["success", "error", "timeout", "error", "running"], "mended": ["error", "error", "error", "success"], "young": ["error", "error"], None: ["error", "error", "error"]}
    async with sf() as session:
        for agent, statuses in stories.items():
            for index, status in enumerate(statuses):
                session.add(RunRow(run_id=f"{agent}-{index}", thread_id=f"{agent}-{index}", user_id="u", assistant_id=agent, status=status, created_at=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=index)))
        await session.commit()
    activity = await RunRepository(sf).agent_activity(user_id="u")
    assert {name: (row["failed"], row["failing"]) for name, row in activity.items()} == {"broken": (3, True), "mended": (3, False), "young": (2, False), "lead_agent": (3, True)}
    await engine.dispose()


async def _waiting_pair(board, request):
    """A result that waits for acceptance, and an approved item of the same chat that builds on it."""
    runs, state, user_id, service, _ = board
    first, workspace = await _finished_item(board, request)
    later = await state.work_item_repo.create(
        user_id=user_id, title="Name the page", description="A name", status="blocked", waiting_on="approval", assignee_kind="agent", assignee="builder", reviewer_agent="checker", source_thread_id="chat", depends_on=[first["id"]]
    )
    return first, await service.start(runs, user_id=user_id, item_id=later["id"]), workspace


@pytest.mark.asyncio
async def test_an_item_waits_for_the_one_it_builds_on_and_starts_when_that_is_accepted(board, runtime):  # noqa: F811
    from app.gateway.routers import work_board as router
    from vassilflow.config.app_config import get_app_config

    runs, state, user_id, service, written = board
    request = runtime[2]
    first, later, _ = await _waiting_pair(board, request)
    assert (later["status"], later["waiting_on"], later["home_thread_id"]) == ("blocked", "items", None) and not service.is_running(later["id"])
    assert [h["kind"] for h in later["history"]] == ["approved", "waits"]
    seen = len(state.chat_model.seen)
    # It takes words meanwhile, a second start changes nothing, and it asks nothing of its owner.
    assert (await service.tell(runs, user_id=user_id, item_id=later["id"], notes="Use a short name"))[1] == "waits"
    assert (await service.start(runs, user_id=user_id, item_id=later["id"]))["waiting_on"] == "items"
    assert later["id"] not in [entry["id"] for entry in (await router.inbox(request, config=get_app_config()))["entries"]]
    assert (await router.get_item(later["id"], request, config=get_app_config()))["waits_for"] == [{"id": first["id"], "key": "VF-1", "title": "Build page", "state": "open"}]
    # Neither can wait for the other in a circle, nor for work from elsewhere.
    stranger = await state.work_item_repo.create(user_id=user_id, title="Other", status="todo")
    with pytest.raises(work_board.BoardError, match="same conversation"):
        await service.start(runs, user_id=user_id, item_id=later["id"], after=[stranger["id"]])
    assert await service.builds_on(user_id, later["id"], first["id"]) and not await service.builds_on(user_id, first["id"], later["id"])
    assert len(state.chat_model.seen) == seen

    await service.accept(request, user_id=user_id, item_id=first["id"])
    await _settle(service, later["id"])
    later = await state.work_item_repo.get(later["id"], user_id=user_id)
    assert later["waiting_on"] == "acceptance" and written[-1] == ("# Work item VF-2: Name the page", ["index.html", "page.html"])
    prompts = state.chat_model.seen[seen:]
    assert "Use a short name" in prompts[0] and all(_BEFORE in prompt and "### VF-1: Build page" in prompt for prompt in prompts)


@pytest.mark.asyncio
async def test_an_item_whose_base_never_comes_asks_its_owner(board, runtime):  # noqa: F811
    runs, state, user_id, service, written = board
    runtime[2].state.auth.permissions.append("threads:delete")
    first, later, _ = await _waiting_pair(board, runtime[2])
    await service.decline(user_id=user_id, item_id=first["id"])
    later = await state.work_item_repo.get(later["id"], user_id=user_id)
    assert (later["status"], later["waiting_on"], later["history"][-1]["stop"]) == ("blocked", "user", {"code": "base_gone", "keys": ["VF-1"]})
    # Its owner runs it on the files of the chat as they are, or drops it.
    await service.start(runs, user_id=user_id, item_id=later["id"])
    await _settle(service, later["id"])
    assert written[-1] == ("# Work item VF-2: Name the page", ["index.html"])

    chain = await state.work_item_repo.create(user_id=user_id, title="Third", status="todo", assignee_kind="agent", assignee="builder", source_thread_id="chat", depends_on=[later["id"]])
    assert (await service.start(runs, user_id=user_id, item_id=chain["id"]))["waiting_on"] == "items"
    await service.delete(runtime[2], user_id=user_id, item_id=later["id"])
    chain = await state.work_item_repo.get(chain["id"], user_id=user_id)
    assert chain["history"][-1]["stop"] == {"code": "base_gone", "keys": ["VF-2"]}
    assert (await service.decline(user_id=user_id, item_id=chain["id"]))["status"] == "cancelled"


@pytest.mark.asyncio
async def test_a_stopped_item_that_changed_nothing_can_wait_and_then_gets_the_new_files(board, runtime):  # noqa: F811
    """Its agent asked for files that another item was still making."""
    from app.gateway.routers import work_board as router
    from vassilflow.config.app_config import get_app_config

    runs, state, user_id, service, written = board
    request = runtime[2]
    first, _ = await _finished_item(board, request)
    state.chat_model.questions = ["Please give me the page"]
    state.observe_model_request, observe = None, state.observe_model_request
    later = await state.work_item_repo.create(user_id=user_id, title="Name the page", description="A name", status="todo", assignee_kind="agent", assignee="builder", source_thread_id="chat")
    later, _ = await _run_item(board, later["id"])
    assert later["waiting_on"] == "user" and later["home_thread_id"]
    [asked] = [p for p in state.chat_model.seen if p.startswith("# Work item VF-2")]
    assert "- VF-1 Build page: waits for the owner to accept it" in asked and "never ask the owner to hand them over" in asked
    assert [other["id"] for other in await service.could_wait_for(user_id, later)] == [first["id"]]

    state.observe_model_request = observe
    part = await state.work_item_repo.create(user_id=user_id, title="A part", status="blocked", waiting_on="user", parent_id=later["id"])
    assert part["id"] in [entry["id"] for entry in (await router.inbox(request, config=get_app_config()))["entries"]]
    later = await service.start(runs, user_id=user_id, item_id=later["id"], after=[first["id"]])
    assert not {part["id"], later["id"]} & {entry["id"] for entry in (await router.inbox(request, config=get_app_config()))["entries"]}
    await state.work_item_repo.delete(part["id"], user_id=user_id)
    assert (later["waiting_on"], later["depends_on"]) == ("items", [first["id"]])
    await service.accept(request, user_id=user_id, item_id=first["id"])
    await _settle(service, later["id"])
    assert written[-1] == ("# Work item VF-2: Name the page", ["index.html", "page.html"])


@pytest.mark.asyncio
async def test_a_proposal_states_which_unfinished_work_it_needs(board, runtime):  # noqa: F811
    runs, state, user_id, service, _ = board
    chat = await runs.create_thread(thread_id="chat")
    capability = await _capability(runtime[2], chat)

    def request(**fields):
        return {"title": "Shop", "goal": "A shop", "parts": [{"title": "All", "description": "All of it", "agent": "builder"}], **fields}

    first = (await capability.propose(request()))["work_item"]["id"]
    assert (await state.work_item_repo.get(first, user_id=user_id))["depends_on"] is None
    for bad, reason in [({}, "Say in `builds_on`"), ({"builds_on": ["VF-9"]}, "names vf-9"), ({"builds_on": "VF-1"}, "takes a list")]:
        assert reason in (await capability.propose(request(**bad)))["error"]
    told = await capability.propose(request(builds_on=["vf-1"]))
    second = told["work_item"]["id"]
    assert "starts by itself when VF-1 is accepted" in told["state"] and (await state.work_item_repo.get(second, user_id=user_id))["depends_on"] == [first]
    assert (await state.work_item_repo.get((await capability.propose(request(builds_on=[])))["work_item"]["id"], user_id=user_id))["depends_on"] == []
    assert "makes a circle" in (await capability.propose(request(revises="VF-1", builds_on=["VF-2"])))["error"]
    # A revision keeps what was stated before.
    assert "work_item" in await capability.propose(request(revises="VF-2"))
    assert (await state.work_item_repo.get(second, user_id=user_id))["depends_on"] == [first]
