"""Gateway side of harness search: the AgentRuns driver and the experiment service.

The loop itself is ``vassilflow.harness_search.loop``. This module gives it real
runs. Every rollout and session is an ordinary run of the requesting user, on a
new thread, under that user's permissions and the deployment's model policy;
the only thing a rollout adds is a server-pinned harness overlay.

An experiment runs as one background task in this process. It never resumes
after a restart: the next read marks it ``interrupted`` and keeps whatever it
had recorded.

Nothing an experiment does reaches the source conversation. Its owner looks at
the results and ``deliver`` then puts the one they accept there: the files, and
one turn with the request and the answer.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import shutil
import time
from collections.abc import Awaitable, Callable, Mapping
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from vassilflow_extension_api.agent_runs import AgentRunError

from app.gateway.extension_agent_runs import start_when_free
from app.gateway.history_seed import reserve_history_write, write_history_seed
from app.gateway.hitl_approval import reject_new_run_when_approval_pending
from app.gateway.services import build_thread_checkpoint_state_mutation_accessor, ensure_checkpoint_history_seeded
from vassilflow.config.app_config import get_app_config
from vassilflow.config.paths import get_paths
from vassilflow.harness_search import evidence, overlay, surface
from vassilflow.harness_search.loop import Experiment, Rollout, SessionReply
from vassilflow.harness_search.selection import RunView
from vassilflow.harness_search.store import NO_PROJECT, HarnessSearchStore, new_id, now
from vassilflow.runtime.context_keys import checkpoint_agent_binding_metadata
from vassilflow.runtime.goal import goal_thread_lock
from vassilflow.runtime.journal import build_checkpoint_history_seed_events
from vassilflow.utils.file_io import await_drained

logger = logging.getLogger(__name__)

_TERMINAL = ("success", "error", "timeout", "interrupted", "waiting_for_input")
THREAD_ROLE_KEY = "harness_search_role"


def _user_message(text: str) -> dict[str, Any]:
    return {"messages": [{"role": "user", "content": text}]}


def _final_text(messages: list[dict[str, Any]]) -> str:
    for message in reversed(messages):
        if isinstance(message, Mapping) and message.get("type") in ("ai", "assistant"):
            content = message.get("content")
            if isinstance(content, str) and content.strip():
                return content
            if isinstance(content, list):
                text = "\n".join(block.get("text", "") for block in content if isinstance(block, Mapping) and block.get("type") == "text")
                if text.strip():
                    return text
    return ""


def results_dir(experiment_dir: Path, label: str) -> Path:
    """The frozen changes of one rollout; its thread may be edited or deleted later."""
    return experiment_dir / "results" / label


def _undecided(label: str | None = None) -> Callable[[Mapping[str, Any]], None]:
    """A check that no decision on the experiment stands, or is half made for another result than ``label``."""

    def check(record: Mapping[str, Any]) -> None:
        if record.get("decision"):
            raise ResultUnavailableError("A decision on this experiment was already made")
        begun = record.get("delivering")
        if begun and begun != label:
            raise ResultUnavailableError(f"Accepting {begun} did not finish. Accept it again to complete it.")

    return check


class ResultUnavailableError(ValueError):
    """The experiment holds no such result to deliver."""


class DeliveryConflictError(RuntimeError):
    """The conversation's files changed since the experiment started."""

    def __init__(self, files: list[str]) -> None:
        super().__init__("These files changed in the conversation since the experiment started: " + ", ".join(files[:20]))
        self.files = files


class AgentRunsDriver:
    """Runs rollouts and sessions as the requesting user's own runs."""

    def __init__(
        self,
        runs: Any,
        *,
        user_id: str,
        experiment_id: str,
        seed_dir: Path,
        settings: Any,
        run_context: Mapping[str, Any] | None = None,
        project_id: str | None = None,
        policy_projects: list[str] | None = None,
        run_store: Any = None,
        event_store: Any = None,
        editor_model: str | None = None,
    ) -> None:
        self._runs = runs
        self._events = event_store
        self._run_store = run_store
        self._user_id = user_id
        self._experiment_id = experiment_id
        self._seed_dir = seed_dir
        self._settings = settings
        self._context = dict(run_context or {})
        # Sessions that edit, choose and reflect may use another model than the request.
        self._session_context = {**self._context, "model_name": editor_model} if editor_model else self._context
        self._project_id = project_id
        self._policy_projects = policy_projects or []

    def _user_data(self, thread_id: str) -> Path:
        return get_paths().sandbox_user_data_dir(thread_id, user_id=self._user_id)

    async def _thread(self, role: str, label: str) -> str:
        return await self._runs.create_thread(policy_projects=self._policy_projects, metadata={THREAD_ROLE_KEY: role, "harness_search_experiment": self._experiment_id, "harness_search_label": label})

    async def _wait(self, thread_id: str, run_id: str) -> tuple[str, str | None]:
        deadline = time.monotonic() + self._settings.rollout_timeout_seconds
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    await self._runs.cancel_and_drain(thread_id=thread_id, run_id=run_id)
                    run = await self._runs.get(thread_id=thread_id, run_id=run_id)
                    return "timeout", run.stop_reason
                try:
                    run = await self._runs.wait(thread_id=thread_id, run_id=run_id, timeout=min(remaining, 600))
                except TimeoutError:
                    continue
                if run.status in _TERMINAL:
                    return run.status, run.stop_reason
        except asyncio.CancelledError:
            # The experiment was cancelled; its run would go on and spend tokens.
            try:
                await self._runs.cancel(thread_id=thread_id, run_id=run_id)
            except AgentRunError:
                logger.warning("Could not cancel harness search run %s", run_id)
            raise

    async def _state(self, thread_id: str) -> dict[str, Any]:
        try:
            state = await self._runs.get_state(thread_id=thread_id)
        except AgentRunError:
            return {}
        return state.get("values") or {}

    async def _trajectory(self, thread_id: str, run_id: str, kept: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Every message of the run, in order.

        Context compaction removes messages from the thread state, so the run's
        event feed is the source. ``kept`` holds the messages that the state
        still has; those the feed leaves out, such as the host's own reminders,
        go in front of the message they preceded.
        """
        if self._events is None or not run_id:
            return kept
        logged: list[dict[str, Any]] = []
        after = 0
        while page := await self._events.list_messages_by_run(thread_id, run_id, limit=500, after_seq=after, user_id=self._user_id):
            after = page[-1]["seq"]
            # Titles and summaries come from other model calls than the agent's.
            logged += [event["content"] for event in page if isinstance(event.get("content"), dict) and (event.get("metadata") or {}).get("caller", "lead_agent") == "lead_agent"]
        known = {message.get("id") for message in logged}
        before: dict[str | None, list[dict[str, Any]]] = {}
        waiting: list[dict[str, Any]] = []
        for message in kept:
            if message.get("id") in known:
                before[message["id"]], waiting = waiting, []
            else:
                waiting.append(message)
        out: list[dict[str, Any]] = []
        for message in logged:
            out += [*before.pop(message.get("id"), []), message]
        return out + waiting

    async def _tokens(self, thread_id: str, run_id: str) -> int:
        """The finished run's token total, or 0 when this deployment keeps none."""
        if not hasattr(self._run_store, "thread_usage"):
            return 0
        usage = await self._run_store.thread_usage([thread_id], user_id=self._user_id)
        return next((int(run["total_tokens"]) for run in usage.get(thread_id, ()) if run["run_id"] == run_id), 0)

    async def rollout(self, label: str, tree: surface.Tree, task: str) -> Rollout:
        thread_id = await self._thread("rollout", label)
        user_data = self._user_data(thread_id)
        await asyncio.to_thread(evidence.seed_thread, self._seed_dir, user_data, tree)
        view = RunView(label=label, thread_id=thread_id)
        try:
            run = await self._runs.start_harness_run(
                thread_id=thread_id,
                input=_user_message(task),
                harness_overlay=overlay.build_payload(tree, label=f"{self._experiment_id}:{label}"),
                context=self._context,
                recursion_limit=self._settings.rollout_recursion_limit,
                idempotency_key=f"{self._experiment_id}:{label}",
                project_tests=self._project_id,
            )
            view.run_id = run.run_id
            view.status, view.stop_reason = await self._wait(thread_id, run.run_id)
            await self._runs.settle(thread_id=thread_id, run_id=run.run_id)
            view.verification = await self._runs.run_verification(thread_id=thread_id, run_id=run.run_id)
            view.tokens = await self._tokens(thread_id, run.run_id)
        except AgentRunError as exc:
            view.status, view.error = "error", f"{exc.status_code}: {exc}"
        state = await self._state(thread_id)
        messages = await self._trajectory(thread_id, view.run_id, [m for m in state.get("messages") or [] if isinstance(m, dict)])
        view.final_text = _final_text(messages)
        view.artifacts = [path for path in state.get("artifacts") or [] if isinstance(path, str)]
        result_dir = results_dir(self._seed_dir.parent, label)

        def keep() -> None:
            view.changed = evidence.changed_files(self._seed_dir, user_data)
            evidence.keep_result(view, user_data, result_dir)

        await asyncio.to_thread(keep)
        return Rollout(view=view, user_data_dir=result_dir, messages=messages)

    async def _session_run(self, thread_id: str, message: str, attempt: int) -> SessionReply:
        context_dir = self._user_data(thread_id) / "workspace" / "context"
        started = time.monotonic()
        try:
            # A follow-up uses the thread of the session that just ended.
            run = await start_when_free(
                lambda: self._runs.start_harness_run(
                    thread_id=thread_id,
                    input=_user_message(message),
                    harness_overlay=overlay.build_payload({}, label="session"),
                    context=self._session_context,
                    recursion_limit=self._settings.session_recursion_limit,
                    idempotency_key=f"{self._experiment_id}:{thread_id}:{attempt}",
                )
            )
            status, stop_reason = await self._wait(thread_id, run.run_id)
        except AgentRunError as exc:
            return SessionReply(text="", context_dir=context_dir, handle=(thread_id, attempt), seconds=time.monotonic() - started, ok=False, error=f"{exc.status_code}: {exc}", thread_id=thread_id)
        text = _final_text([m for m in (await self._state(thread_id)).get("messages") or [] if isinstance(m, dict)])
        ok = status == "success"
        error = "" if ok else f"session ended {status}" + (f" ({stop_reason})" if stop_reason else "")
        return SessionReply(text=text, context_dir=context_dir, handle=(thread_id, attempt), seconds=time.monotonic() - started, ok=ok, error=error, thread_id=thread_id)

    async def session(self, label: str, message: str, context_root: Path) -> SessionReply:
        thread_id = await self._thread("session", label)
        target = self._user_data(thread_id) / "workspace" / "context"

        def place() -> None:
            # Moved, not copied: the session's thread keeps the evidence it read.
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(context_root, target)
            evidence.copy_source(self._seed_dir, target / "source")

        await asyncio.to_thread(place)
        return await self._session_run(thread_id, message, 1)

    async def follow_up(self, handle: Any, message: str) -> SessionReply:
        thread_id, attempt = handle
        return await self._session_run(thread_id, message, attempt + 1)


class HarnessSearchService:
    """One experiment at a time per Gateway process: rollouts share the model servers."""

    def __init__(self, store: HarnessSearchStore | None = None) -> None:
        self.store = store or HarnessSearchStore()
        self._task: asyncio.Task | None = None
        self._current: tuple[str, str] | None = None
        self._starting = False
        self._swept: set[str] = set()
        self._saving = asyncio.Lock()

    def _sweep(self, user_id: str) -> None:
        # An experiment of this process starts after its owner's sweep, so what the sweep finds is older.
        if user_id not in self._swept:
            self._swept.add(user_id)
            self.store.interrupt_unfinished(user_id)

    def get(self, user_id: str, experiment_id: str) -> dict[str, Any] | None:
        self._sweep(user_id)
        return self.store.get_experiment(user_id, experiment_id)

    def list(self, user_id: str) -> list[dict[str, Any]]:
        self._sweep(user_id)
        return self.store.list_experiments(user_id)

    @property
    def busy(self) -> bool:
        return self._starting or (self._task is not None and not self._task.done())

    async def _update(self, user_id: str, experiment_id: str, *, check: Callable[[Mapping[str, Any]], None] | None = None, **changes: Any) -> dict[str, Any]:
        """Change fields of the record; the owner may decide on a result while the experiment still writes."""

        def write() -> dict[str, Any]:
            record = self.store.get_experiment(user_id, experiment_id) or {}
            if check is not None:
                check(record)
            record = {**record, **changes}
            self.store.save_experiment(user_id, record)
            return record

        async with self._saving:
            return await await_drained(asyncio.to_thread(write))

    async def start(
        self,
        runs: Any,
        *,
        user_id: str,
        source_thread_id: str,
        project_id: str | None,
        task: str,
        k: int,
        mode: str = "parallel",
        run_context: Mapping[str, Any] | None = None,
        editor_model: str | None = None,
        policy_projects: list[str] | None = None,
        run_store: Any = None,
        event_store: Any = None,
    ) -> dict[str, Any]:
        if self.busy:
            raise RuntimeError("Another harness search experiment is running; wait for it or cancel it")
        # Taken before the first await, so two starts at once cannot both go on.
        self._starting = True
        try:
            return await self._begin(
                runs,
                user_id=user_id,
                source_thread_id=source_thread_id,
                project_id=project_id,
                task=task,
                k=k,
                mode=mode,
                run_context=run_context,
                editor_model=editor_model,
                policy_projects=policy_projects or [],
                run_store=run_store,
                event_store=event_store,
            )
        finally:
            self._starting = False

    async def _begin(
        self,
        runs: Any,
        *,
        user_id: str,
        source_thread_id: str,
        project_id: str | None,
        task: str,
        k: int,
        mode: str,
        run_context: Mapping[str, Any] | None,
        editor_model: str | None,
        policy_projects: list[str],
        run_store: Any,
        event_store: Any,
    ) -> dict[str, Any]:
        self._sweep(user_id)
        settings = get_app_config().harness_search
        experiment_id = new_id("hx")
        work_dir = self.store.experiment_dir(user_id, experiment_id)
        seed_dir = work_dir / "seed"
        source = get_paths().sandbox_user_data_dir(source_thread_id, user_id=user_id)
        seed = await asyncio.to_thread(evidence.snapshot_seed, source, seed_dir)
        record: dict[str, Any] = {
            "experiment_id": experiment_id,
            "state": "queued",
            "source_thread_id": source_thread_id,
            "project_id": project_id,
            "task": task,
            "k": k,
            "mode": mode,
            "run_context": dict(run_context or {}),
            "editor_model": editor_model,
            "policy_projects": policy_projects,
            "seed": seed,
            "created_at": now(),
        }
        self.store.save_experiment(user_id, record)
        driver = AgentRunsDriver(
            runs,
            user_id=user_id,
            experiment_id=experiment_id,
            seed_dir=seed_dir,
            settings=settings,
            run_context=run_context,
            project_id=project_id,
            policy_projects=policy_projects,
            run_store=run_store,
            event_store=event_store,
            editor_model=editor_model,
        )
        experiment = Experiment(
            driver=driver,
            work_dir=work_dir,
            task=task,
            k=k,
            mode=mode,
            seed_dir=seed_dir,
            library=await asyncio.to_thread(self._library, user_id, project_id, policy_projects),
            max_parallel=settings.max_parallel,
            deadline=time.monotonic() + settings.max_experiment_seconds,
            on_progress=lambda result: self._update(user_id, experiment_id, result=result),
        )
        self._current = (user_id, experiment_id)
        self._task = asyncio.create_task(self._run(user_id, record, experiment), name=f"harness-search-{experiment_id}")
        return record

    def _library(self, user_id: str, project_id: str | None, policy_projects: list[str]) -> list[dict[str, Any]]:
        """The project's lessons, without those whose text has a data policy that this experiment does not follow."""
        return [entry for entry in self.store.lessons(user_id, project_id=project_id or NO_PROJECT) if set(entry.get("policy_projects") or []) <= set(policy_projects)]

    async def _run(self, user_id: str, record: Mapping[str, Any], experiment: Experiment) -> None:
        experiment_id = record["experiment_id"]
        ending: dict[str, Any] = {}
        try:
            await self._update(user_id, experiment_id, state="running", started_at=now())
            result = await experiment.run()
            ending = {"state": "succeeded" if result["outcome"] == "completed" else "failed", "error": result.get("error"), "result": result}
            if experience := (result.get("reflection") or {}).get("experience"):
                ending["lesson_id"] = await asyncio.to_thread(self._keep_lesson, user_id, record, result, experience)
        except asyncio.CancelledError:
            ending = {"state": "cancelled"}
            raise
        except Exception as exc:
            logger.exception("Harness search experiment %s failed", experiment_id)
            ending.update(state="failed", error=f"{type(exc).__name__}: {exc}"[:1000])
        finally:
            self._current = None
            await self._update(user_id, experiment_id, **ending, finished_at=now())

    def _keep_lesson(self, user_id: str, record: Mapping[str, Any], result: Mapping[str, Any], experience: Mapping[str, str]) -> str | None:
        """Store the lesson; the result does not depend on it."""
        try:
            return self.store.add_lesson(
                user_id,
                project_id=record["project_id"],
                experiment_id=record["experiment_id"],
                task=record["task"],
                label=result["chosen"],
                why=result["selection"]["why"],
                harness=result["chosen_harness"],
                experience=experience,
                policy_projects=record["policy_projects"],
            )["lesson_id"]
        except (OSError, ValueError):
            logger.exception("Could not store the lesson of harness search experiment %s", record["experiment_id"])
            return None

    async def cancel(self, user_id: str, experiment_id: str) -> bool:
        if self._current != (user_id, experiment_id) or self._task is None or self._task.done():
            return False
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        return True

    def rollout(self, user_id: str, experiment_id: str, label: str) -> tuple[dict[str, Any], dict[str, Any], Path, Path]:
        """The record, one finished rollout, the files it left and the freeze it started from."""
        record = self.get(user_id, experiment_id)
        if record is None:
            raise KeyError(experiment_id)
        view = ((record.get("result") or {}).get("rollouts") or {}).get(label)
        if view is None:
            raise ResultUnavailableError(f"This experiment has no result {label!r}")
        folder = self.store.experiment_dir(user_id, experiment_id)
        result = results_dir(folder, label)
        if view["changed"] and not evidence.result_is_whole(view["changed"], view.get("deleted") or [], result):
            raise ResultUnavailableError(f"The files of {label} are no longer complete")
        return record, view, result, folder / "seed"

    def awaiting_decision(self, user_id: str) -> list[dict[str, Any]]:
        """Experiments with a result that their owner neither accepted nor declined."""
        # Records without a mode are of the earlier version, which had nothing to accept.
        return [record for record in self.list(user_id) if record.get("mode") and (record.get("result") or {}).get("chosen") and not record.get("decision")]

    async def decline(self, user_id: str, experiment_id: str) -> dict[str, Any]:
        """Note that the owner keeps the conversation as it is."""
        if await asyncio.to_thread(self.get, user_id, experiment_id) is None:
            raise KeyError(experiment_id)
        return await self._update(user_id, experiment_id, check=_undecided(), decision={"action": "declined", "at": now()})

    async def deliver(self, request: Any, user_id: str, experiment_id: str, label: str) -> dict[str, Any]:
        """Put one result into the source conversation: its file changes, and the request and answer as a turn.

        The conversation may have moved on. A file that changed there since the
        freeze, and differs from the result, stops the delivery before anything
        is written. What is replaced is kept in the experiment's folder. A
        delivery that broke off is completed by accepting the same result again.
        """
        record, view, result_dir, seed_dir = await asyncio.to_thread(self.rollout, user_id, experiment_id, label)
        if not (view["changed"] or view["final_text"].strip()):
            raise ResultUnavailableError(f"{label} left no result")
        # Once begun it runs to its end or undoes itself, whatever happens to the caller.
        return await await_drained(self._deliver(request, user_id, record, view, result_dir, seed_dir))

    async def _deliver(self, request: Any, user_id: str, record: Mapping[str, Any], view: Mapping[str, Any], result_dir: Path, seed_dir: Path) -> dict[str, Any]:
        thread_id, experiment_id, label = record["source_thread_id"], record["experiment_id"], view["label"]
        source_dir = get_paths().sandbox_user_data_dir(thread_id, user_id=user_id)
        messages = [HumanMessage(content=record["task"], id=f"{experiment_id}-{label}-request")]
        if view["final_text"].strip():
            messages.append(AIMessage(content=view["final_text"], id=f"{experiment_id}-{label}-answer"))
        async with goal_thread_lock(thread_id):
            # A thread older than the event feed gets its history there first, or this turn would hide it.
            await ensure_checkpoint_history_seeded(request, thread_id=thread_id, assistant_id=None)
            async with reserve_history_write(request, thread_id, user_id) as reservation:
                await reject_new_run_when_approval_pending(request, thread_id)
                # A delete may have won since the caller's access was checked.
                if not await request.app.state.thread_store.check_access(thread_id, user_id, require_existing=True):
                    raise ResultUnavailableError("The conversation was deleted")
                accessor, config = await build_thread_checkpoint_state_mutation_accessor(request, thread_id=thread_id, as_node="harness_search")

                async def told() -> bool:
                    """Whether the agent's state already holds the turn."""
                    values = getattr(await accessor.aget(config), "values", None) or {}
                    return any(getattr(message, "id", None) == messages[0].id for message in values.get("messages") or [])

                begun = await told()
                await self._update(user_id, experiment_id, check=_undecided(label), delivering=label)
                if not begun:
                    try:
                        await self._write_result(user_id, experiment_id, view, messages, accessor, config, told, result_dir=result_dir, source_dir=source_dir, seed_dir=seed_dir)
                    except BaseException:
                        # Nothing of it stayed, so every decision is open again.
                        await self._update(user_id, experiment_id, delivering=None)
                        raise
                shown = await request.app.state.run_event_store.list_messages(thread_id, limit=200, user_id=None)
                if not any(isinstance(event.get("content"), Mapping) and event["content"].get("id") == messages[0].id for event in shown):
                    events = build_checkpoint_history_seed_events(messages, thread_id=thread_id, run_id_prefix="")
                    # The host's turns have a number for a run id; this one belongs to the result alone.
                    turn = f"checkpoint-seed-{thread_id}-{int(hashlib.sha256(messages[0].id.encode()).hexdigest()[:15], 16)}"
                    await write_history_seed(request, [{**event, "run_id": turn} for event in events], reservation=reservation, seed_kind="checkpoint", thread=reservation.thread if reservation else None)
                return await self._update(user_id, experiment_id, delivering=None, decision={"action": "accepted", "label": label, "files": view["changed"], "at": now()})

    async def _write_result(
        self,
        user_id: str,
        experiment_id: str,
        view: Mapping[str, Any],
        messages: list[Any],
        accessor: Any,
        config: Mapping[str, Any],
        told: Callable[[], Awaitable[bool]],
        *,
        result_dir: Path,
        source_dir: Path,
        seed_dir: Path,
    ) -> None:
        """The files and the agent's state, both or neither."""
        changed = view["changed"]
        attempts = self.store.experiment_dir(user_id, experiment_id) / "replaced"

        def write_files() -> Path:
            if conflicts := evidence.merge_conflicts(changed, evidence.changed_files(seed_dir, source_dir), result_dir, source_dir):
                raise DeliveryConflictError(conflicts)
            # An attempt that broke off keeps its folder: it may hold the only originals.
            kept_dir = attempts / str(sum(1 for _ in attempts.iterdir()) + 1 if attempts.is_dir() else 1)
            evidence.put_changes(changed, result_dir, source_dir, kept_dir)
            return kept_dir

        try:
            kept_dir = await asyncio.to_thread(write_files)
        except evidence.UnsafeTargetError as exc:
            raise ResultUnavailableError(f"This result does not fit into the conversation's files: {exc}") from exc
        artifacts = [path for path in view.get("artifacts") or [] if (source_dir / path.removeprefix("/mnt/user-data/")).is_file()]
        try:
            binding = checkpoint_agent_binding_metadata(await accessor.aget_metadata(config))
            await accessor.aupdate({**config, "metadata": binding}, {"messages": messages, "artifacts": artifacts}, as_node="harness_search")
        except BaseException:
            try:
                if await told():
                    return
            except Exception:
                logger.warning("Could not read the state of the conversation after a failed write; its files go back", exc_info=True)
            # The agent does not know about the files, so they go back.
            await asyncio.to_thread(evidence.undo_changes, changed, source_dir, kept_dir)
            raise


def get_harness_search_service(app: Any) -> HarnessSearchService:
    service = getattr(app.state, "harness_search", None)
    if service is None:
        service = HarnessSearchService()
        app.state.harness_search = service
    return service
