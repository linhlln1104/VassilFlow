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

from app.gateway import work_board
from vassilflow.approvals.store import ApprovalStore
from vassilflow.persistence.base import Base
from vassilflow.persistence.run import RunRepository
from vassilflow.persistence.run.model import RunRow
from vassilflow.persistence.work_board import AgentTeamRepository, WorkItemRepository

# -- parsing and prompts -----------------------------------------------------------


def test_review_and_plan_parsing_are_strict():
    assert work_board.parse_review("<notes>Fix the header</notes>\n```verdict\nCHANGES\n```") == ("CHANGES", "Fix the header")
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


def test_prompts_name_the_files_so_that_a_step_need_not_search(tmp_path):
    for rel in ("workspace/app/main.py", "workspace/node_modules/x/index.js", "uploads/spec.md", "outputs/report.md"):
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
    assert "is not a reason for CHANGES, even when the task asks for it" in limited["review"]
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

    def __init__(self, reviews: list[str], plan: str | None = None, replans: list[str] | None = None, fail_work: bool = False):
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
            return AIMessage(content=f"<notes>{'Add a footer' if decision == 'CHANGES' else 'Good'}</notes>\n```verdict\n{decision}\n```")
        if prompt.startswith("You lead") and "could not be finished" in prompt:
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
        await asyncio.wait_for(asyncio.shield(task), 30)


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
    assert done["status"] == "done", done["blocked_reason"]
    kinds = [(h["kind"], h.get("decision")) for h in done["history"]]
    assert kinds == [("started", None), ("work", None), ("review", "CHANGES"), ("work", None), ("review", "APPROVE"), ("done", None)]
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
    item = await state.work_item_repo.create(user_id=user_id, title="Web app", status="todo", assignee_kind="team", assignee=team["id"], project_id="p1")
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
    item = await state.work_item_repo.create(user_id=user_id, title="Page", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent="checker")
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
async def test_endless_changes_block_the_item_for_the_user(board):
    runs, state, user_id, service, _ = board
    state.chat_model = Script(["CHANGES"] * 5)
    item = await state.work_item_repo.create(user_id=user_id, title="Build page", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent="checker")
    await service.start(runs, user_id=user_id, item_id=item["id"])
    await _settle(service, item["id"])
    blocked = await state.work_item_repo.get(item["id"], user_id=user_id)
    assert blocked["status"] == "blocked" and blocked["waiting_on"] == "user"
    assert "still asks for changes after 2 rounds" in blocked["blocked_reason"]
    assert [h["kind"] for h in blocked["history"]].count("review") == 3


@pytest.mark.asyncio
async def test_a_team_lead_plans_and_subtasks_build_on_each_other(board):
    from vassilflow.config.paths import get_paths

    runs, state, user_id, service, written = board
    plan = '```subtasks\n[{"title": "API layer", "description": "routes", "assignee": "backend"}, {"title": "Page", "description": "UI", "assignee": "builder"}]\n```'
    state.chat_model = Script([], plan=plan)
    team = await state.agent_team_repo.create(user_id=user_id, name="Web", lead_agent="lead", reviewer_agent="checker", members=[{"agent": "backend", "role": "API"}, {"agent": "builder", "role": "UI"}])
    item = await state.work_item_repo.create(user_id=user_id, title="Web app", status="todo", assignee_kind="team", assignee=team["id"])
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
    item = await state.work_item_repo.create(user_id=user_id, title="Web app", status="todo", assignee_kind="team", assignee=team["id"])
    await service.start(runs, user_id=user_id, item_id=item["id"])
    await _settle(service, item["id"])
    blocked = await state.work_item_repo.get(item["id"], user_id=user_id)
    assert blocked["status"] == "blocked" and "rejected twice" in blocked["blocked_reason"]
    assert [h["kind"] for h in blocked["history"]].count("plan_rejected") == 2


def _plan(*entries: tuple) -> str:
    return "```subtasks\n" + json.dumps([{"title": title, "description": f"{title} work", "assignee": agent, **({"after": after[0]} if after else {})} for title, agent, *after in entries]) + "\n```"


async def _team_item(state, user_id, **fields):
    team = await state.agent_team_repo.create(user_id=user_id, name="Web", lead_agent="lead", reviewer_agent="checker", members=[{"agent": "backend", "role": "API"}, {"agent": "builder", "role": "UI"}])
    return await state.work_item_repo.create(user_id=user_id, title="Web app", description="Both halves", status="todo", assignee_kind="team", assignee=team["id"], **fields)


async def _run_item(board, item_id):
    runs, state, user_id, service, _ = board
    await service.start(runs, user_id=user_id, item_id=item_id)
    await _settle(service, item_id)
    subtasks = await state.work_item_repo.list(user_id=user_id, parent_id=item_id)
    return await state.work_item_repo.get(item_id, user_id=user_id), subtasks


@pytest.mark.asyncio
async def test_the_lead_replans_what_a_failed_subtask_left_open(board):
    from vassilflow.config.paths import get_paths

    _, state, user_id, _, written = board
    state.chat_model = Script(["APPROVE", "CHANGES", "CHANGES", "CHANGES"], plan=_plan(("API layer", "backend"), ("Page", "builder"), ("Polish", "builder")), replans=[_plan(("Smaller page", "builder"))])
    item = await _team_item(state, user_id)
    parent, subtasks = await _run_item(board, item["id"])
    assert parent["status"] == "done", parent["blocked_reason"]
    assert [(s["title"], s["status"]) for s in subtasks] == [("API layer", "done"), ("Page", "cancelled"), ("Polish", "cancelled"), ("Smaller page", "done")]
    assert [h["kind"] for h in parent["history"]] == ["started", "planned", "merged", "replanned", "merged", "done"]
    replanned = parent["history"][3]
    assert replanned["key"] == "VF-3" and replanned["replaced"] == ["VF-3", "VF-4"] and [s["title"] for s in replanned["subtasks"]] == ["Smaller page"]
    prompt = next(p for p in state.chat_model.seen if "could not be finished" in p)
    for part in ("Both halves", "Page work", "still asks for changes after 2 rounds", "Add a footer", "Done: wrote the page.", "- VF-2 API layer", "- VF-4 Polish (`builder`): Polish work"):
        assert part in prompt
    # The new subtask starts from the finished work only, not from the stopped one's files.
    assert written[-1] == ("# Work item VF-5: Smaller page", ["backend.html"])
    home = get_paths().sandbox_user_data_dir(parent["home_thread_id"], user_id=user_id) / "workspace"
    assert sorted(p.name for p in home.glob("*.html")) == ["backend.html", "page.html"]


@pytest.mark.parametrize(("limit", "fail_work", "replanned"), [(0, False, 0), (1, False, 1), (2, False, 2), (2, True, 0)])
@pytest.mark.asyncio
async def test_replanning_is_bounded_and_leaves_provider_errors_to_the_user(board, limit, fail_work, replanned):
    _, state, user_id, service, _ = board
    service.settings().max_replans = limit
    state.chat_model = Script(["CHANGES"] * 20, plan=_plan(("Page", "builder")), replans=[_plan((f"Page {n}", "builder")) for n in (1, 2)], fail_work=fail_work)
    item = await _team_item(state, user_id)
    parent, subtasks = await _run_item(board, item["id"])
    assert parent["status"] == "blocked" and parent["waiting_on"] == "subtask"
    assert f"Subtask VF-{2 + replanned} is blocked" in parent["blocked_reason"]
    assert ("provider down" in parent["blocked_reason"]) == fail_work
    assert [h["kind"] for h in parent["history"]].count("replanned") == replanned
    assert [s["status"] for s in subtasks] == ["cancelled"] * replanned + ["blocked"]


async def _inbox(state, user_id):
    from starlette.requests import Request

    from app.gateway.routers import work_board as router_module
    from vassilflow.config.app_config import get_app_config

    request = Request({"type": "http", "app": SimpleNamespace(state=state), "headers": [], "state": {"user": SimpleNamespace(id=user_id)}})
    return (await inspect.unwrap(router_module.inbox)(request, config=get_app_config()))["entries"]


@pytest.mark.parametrize("reviewer", [None, "checker"])
@pytest.mark.asyncio
async def test_a_worker_that_asks_waits_for_the_answer_instead_of_being_done(board, reviewer):
    from vassilflow.config.paths import get_paths

    runs, state, user_id, _, _ = board
    state.chat_model = Script([])
    state.chat_model.questions = ["Which footer text?"]
    item = await state.work_item_repo.create(user_id=user_id, title="Page", description="Build it", status="todo", assignee_kind="agent", assignee="builder", reviewer_agent=reviewer)
    asked, _ = await _run_item(board, item["id"])
    assert (asked["status"], asked["waiting_on"]) == ("blocked", "user") and "builder asks: Which footer text?" in asked["blocked_reason"]
    assert not any(p.startswith("You review") for p in state.chat_model.seen)
    # One entry for it: the thread that holds the question is linked, not listed again.
    assert [(e["kind"], e["thread_id"]) for e in await _inbox(state, user_id)] == [("work_item", asked["home_thread_id"])]
    chat = {"thread_id": asked["home_thread_id"]}
    run = await runs.start(**chat, input={"messages": [{"type": "human", "content": "The footer says 2026"}]})
    await runs.wait(**chat, run_id=run.run_id, timeout=10)
    done, _ = await _run_item(board, item["id"])
    assert done["status"] == "done", done["blocked_reason"]
    assert await _inbox(state, user_id) == []
    # The reviewer has its own thread and learns there what the user answered.
    reviews = [h for h in done["history"] if h["kind"] == "review"]
    assert len(reviews) == bool(reviewer) and [h["told"] for h in done["history"] if h.get("told")] == [["The footer says 2026"]]
    for review in reviews:
        brief = get_paths().sandbox_user_data_dir(review["thread_id"], user_id=user_id) / "workspace/.review/brief.md"
        assert "## What the owner told the worker" in brief.read_text(encoding="utf-8") and "The footer says 2026" in brief.read_text(encoding="utf-8")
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
    assert {e["key"]: e["thread_id"] for e in await _inbox(state, user_id)} == dict.fromkeys(("VF-1", "VF-2"), subtask["home_thread_id"])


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
    state.chat_model = Script(["CHANGES"] * 3, plan=_plan(("Page", "builder")), replans=["```needs_user\nWhich footer text?\n```", _plan(("Page with footer", "builder"))])
    item = await _team_item(state, user_id)
    parent, _ = await _run_item(board, item["id"])
    assert parent["status"] == "blocked" and parent["waiting_on"] == "user" and "Which footer text?" in parent["blocked_reason"]
    assert parent["history"][-2]["kind"] == "needs_user"
    await state.work_item_repo.update(item["id"], user_id=user_id, description="The footer says 2026")
    worked = len(written)
    parent, subtasks = await _run_item(board, item["id"])
    assert parent["status"] == "done", parent["blocked_reason"]
    assert [(s["title"], s["status"]) for s in subtasks] == [("Page", "cancelled"), ("Page with footer", "done")]
    # The lead answered first; the stopped subtask did not run again.
    assert [title for title, _ in written[worked:]] == ["# Work item VF-3: Page with footer"]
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
        item = await crew.items.create(user_id=user_id, title="Web app", status="todo", assignee_kind="team", assignee=team["id"], source_thread_id=source)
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
    assert kinds == [("started", None, None), ("planned", None, None), ("merged", None, None), ("merged", True, None), ("merged", None, None), ("combined_review", None, "APPROVE"), ("done", None, None)]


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
    briefs = []

    class Reviewer(Script):
        async def ainvoke(self, messages):
            prompt = str(messages[-1].content)
            if prompt.startswith("You lead") and "changes in the combined result" in prompt:
                return AIMessage(content=_plan(("Glue", "builder", [])))
            if prompt.startswith("You review work item VF-1:"):
                briefs.append("The last review asked for changes" in prompt)
                return AIMessage(content=f"<notes>Point {len(briefs)}</notes>\n```verdict\n{'APPROVE' if len(briefs) == 3 else 'CHANGES'}\n```")
            return await super().ainvoke(messages)

    plan = _plan(("Api", "backend", []), ("Page", "builder", []))
    item_id = await crew.start(plan)
    crew.state.chat_model = Reviewer([], plan=plan)
    parent, _ = await crew.finish(item_id)
    assert parent["status"] == "blocked" and "Point 2" in parent["blocked_reason"]
    await crew.service.start(crew.runs, user_id=crew.user_id, item_id=item_id)
    parent, _ = await crew.finish(item_id)
    assert parent["status"] == "done", parent["blocked_reason"]
    assert briefs == [False, True, True]
    threads = [h["thread_id"] for h in parent["history"] if h["kind"] == "combined_review"]
    texts = [(get_paths().sandbox_user_data_dir(t, user_id=crew.user_id) / work_board._REVIEW_BRIEF).read_text(encoding="utf-8") for t in threads]
    assert ["## What the last review asked for\nPoint 1" in texts[1], "## What the last review asked for\nPoint 2" in texts[2], "last review" in texts[0]] == [True, True, False]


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
    item = await items.create(user_id=user_id, title="Page", status="done", assignee_kind="agent", assignee="builder")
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
    item = await state.work_item_repo.create(user_id=user_id, title="Orphan", status="in_progress", phase="working", assignee_kind="agent", assignee="builder")
    await service.sweep()
    swept = await state.work_item_repo.get(item["id"], user_id=user_id)
    assert swept["status"] == "blocked" and "restarted" in swept["blocked_reason"]
    ghost = await state.work_item_repo.create(user_id=user_id, title="Ghost", status="todo", assignee_kind="agent", assignee="nobody")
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

        # A parent counts its lead, its subtasks' workers and their reviewers, each run once.
        async def seed_runs():
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all, tables=[Base.metadata.tables["runs"]])
            user_id, items = str(owner.id), app.state.work_item_repo
            parent = await items.create(user_id=user_id, title="App", home_thread_id="lead", history=[{"kind": "planned", "run_id": "r1"}])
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
