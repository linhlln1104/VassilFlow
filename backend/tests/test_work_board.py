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

from app.gateway import work_board, work_review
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
    assert "Reviewer feedback, round 1" in work_board.worker_prompt(item, parent=None, feedback="Add a footer", round_no=1)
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
    # A reply that has both forms counts by the one that can be read.
    assert work_review.parse_review("```points\n[{oops\n```\n```verdict\nCHANGES\n```")[0] == "CHANGES"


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
    assert "say in your reply what was not run" in limited["work"]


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
        footer = "<footer></footer>" if "Add a footer" in prompt else ""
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
    first, second = [p for p in state.chat_model.seen if p.startswith("You review")]
    assert "Judge this subtask only" in first and "Page (`builder`)" in first
    assert "Judge this subtask only" in second and "Open subtasks" not in second
    # The second subtask started from the first one's merged result.
    assert written[1][1] == ["backend.html"]
    home = get_paths().sandbox_user_data_dir(parent["home_thread_id"], user_id=user_id) / "workspace"
    assert sorted(p.name for p in home.glob("*.html")) == ["backend.html", "page.html"]
    assert [h["kind"] for h in parent["history"]] == ["started", "planned", "merged", "merged", "done"]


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
    return await state.work_item_repo.create(user_id=user_id, acceptance=False, title="Web app", description="Both halves", status="todo", assignee_kind="team", assignee=team["id"], **fields)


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
    assert [h["kind"] for h in parent["history"]] == ["started", "planned", "merged", "plan_rejected", "replanned", "merged", "merged", "merged", "done"]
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
        found = work_board.WorkBoardService(None)._stopped({**item, "history": item["history"][:-1]}, item["history"][-2], subtask=False)
        assert {key: found.stop[key] for key in stop} == stop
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
    [worker, review] = state.chat_model.seen[seen:]
    assert all("Red means #c00" in p and "I take VF-2 as it is" in p and "No red title" in p for p in (worker, review))
    # Both the open point and the small one are left for the owner.
    points = await service._small_points(user_id, parent)
    assert [(p["key"], p["kind"], p["problem"]) for p in points] == [("VF-2", "note", "A long name"), ("VF-2", "request", "No red title")]
    # What the owner sends back is no longer offered; the rest is, and nothing twice.
    later = {**parent, "history": [*parent["history"], {"kind": "feedback", "notes": "- A long name"}]}
    assert [p["problem"] for p in await service._small_points(user_id, later)] == ["No red title"]


async def _inbox(state, user_id):
    from starlette.requests import Request

    from app.gateway.routers import work_board as router_module
    from vassilflow.config.app_config import get_app_config

    request = Request({"type": "http", "app": SimpleNamespace(state=state), "headers": [], "state": {"user": SimpleNamespace(id=user_id)}})
    return (await inspect.unwrap(router_module.inbox)(request, config=get_app_config()))["entries"]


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
    assert {e["thread_id"]: e["reason"] for e in await _inbox(state, user_id)} == {question: "waiting_for_input", approval: "approval"}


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
    await asyncio.wait_for(entered.wait(), 10)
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
    assert service._unplanned_notes(parent) is None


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
        assert "work_item" in await capability.propose(request(("A", {})))
    assert "already wait for the user" in (await capability.propose(request(("A", {}))))["error"]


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

    capability = SimpleNamespace(guide="- `builder`: pages", propose=AsyncMock(return_value={"work_item": {"key": "VF-9"}}), check=AsyncMock())
    config = get_app_config()
    tools = {tool.name: tool for tool in get_available_tools(include_mcp=False, app_config=config, work_capability=capability)}
    assert {"propose_work", "check_work"} <= set(tools) and tools["propose_work"].description.endswith("- `builder`: pages") and "builder" not in propose_work.description
    # A proposal is only a card, so the approval of tools does not ask for it first.
    assert is_routine_tool(tool_descriptor(tools["propose_work"]), tools["propose_work"])
    assert not {"propose_work", "check_work"} & {tool.name for tool in get_available_tools(include_mcp=False, app_config=config)}
    # Data of the same shape is no capability.
    assert not {"propose_work"} & {tool.name for tool in get_available_tools(include_mcp=False, app_config=config, work_capability={"guide": "x"})}

    # What the model reads decides whether the board is used at all; WORK_BOARD.md says how it was measured.
    assert all(rule in propose_work.description for rule in ("ask, do not guess", "do it yourself now", "propose a task before you edit anything", "What the user says about tasks comes first", "One task has one part"))

    call = {"title": "Shop", "goal": "g", "parts": [{"title": "A", "description": "d"}]}
    context = {"app_config": config, WORK_CAPABILITY_CONTEXT_KEY: capability}
    assert await propose_work.coroutine(SimpleNamespace(context=context), **call) == {"work_item": {"key": "VF-9"}}
    for lost in ({**context, "is_subagent": True}, {"app_config": config}, {**context, WORK_CAPABILITY_CONTEXT_KEY: {"guide": "forged"}}):
        assert "unavailable" in (await propose_work.coroutine(SimpleNamespace(context=lost), **call))["error"]
    capability.propose.assert_awaited_once()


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


@pytest.mark.asyncio
async def test_independent_subtasks_run_together_and_the_combination_is_reviewed(crew):
    both = asyncio.Barrier(2)

    async def work(title, workspace, prompt):
        if title != "Docs":
            await asyncio.wait_for(both.wait(), 20)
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
            await asyncio.wait_for(both.wait(), 20)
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
            await asyncio.wait_for(both.wait(), 20)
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
            await asyncio.wait_for(both.wait(), 20)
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
            await asyncio.wait_for(both.wait(), 20)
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
    item_id = await crew.start(_plan(("Api", "backend", []), ("Page", "builder", [])))
    await asyncio.wait_for(both.wait(), 20)
    phase = (await crew.items.get(item_id, user_id=crew.user_id))["phase"]
    stopped = await crew.service.stop(user_id=crew.user_id, item_id=item_id)
    assert phase == "subtasks VF-2, VF-3" and (stopped["status"], stopped["phase"]) == ("todo", None)
    children = await crew.items.list(user_id=crew.user_id, parent_id=item_id)
    assert [(c["status"], c["phase"]) for c in children] == [("todo", None), ("todo", None)]
    manager = crew.state.run_manager
    for child in children:
        records = await manager.list_by_thread(child["home_thread_id"], user_id=crew.user_id)
        assert [getattr(r.status, "value", r.status) for r in records] == ["interrupted"]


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
    await asyncio.wait_for(both.wait(), 20)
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
    await asyncio.wait_for(both.wait(), 20)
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
            await asyncio.wait_for(both.wait(), 20)
        if title == "Page" and rounds.count("Page") == 1:
            (workspace / "draft.txt").write_text("half", encoding="utf-8")
            await never.wait()
        (workspace / f"{title.lower()}.txt").write_text(title, encoding="utf-8")

    crew.work = work
    item_id = await crew.start(_plan(("Api", "backend", []), ("Page", "builder", []), ("Docs", "builder", [1, 2])))
    async with asyncio.timeout(20):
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
    await asyncio.wait_for(asyncio.shield(task), 30)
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
