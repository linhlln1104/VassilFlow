"""Gateway side of harness search: the AgentRuns driver and the experiment service.

The loop itself is ``vassilflow.harness_search.loop``. This module gives it real
runs. Every rollout and session is an ordinary run of the requesting user, on a
new thread, under that user's permissions and the deployment's model policy;
the only thing a rollout adds is a server-pinned harness overlay.

An experiment runs as one background task in this process. It never resumes
after a restart: the next read marks it ``interrupted`` and keeps whatever it
had recorded.
"""

from __future__ import annotations

import asyncio
import logging
import shutil
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from vassilflow_extension_api.agent_runs import AgentRunError

from app.gateway.extension_agent_runs import start_when_free
from vassilflow.config.app_config import get_app_config
from vassilflow.config.paths import get_paths
from vassilflow.harness_search import evidence, overlay, surface
from vassilflow.harness_search.loop import Experiment, Rollout, SessionReply
from vassilflow.harness_search.selection import RunView
from vassilflow.harness_search.store import HarnessSearchStore, new_id, now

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


async def approved_overlay_for_run(user_id: str | None, project_context: Mapping[str, Any] | None, thread_id: str) -> dict[str, Any] | None:
    """The project's approved harness as an overlay, with its skills placed in the thread.

    Ordinary runs only get one when ``harness_search.apply_approved`` is on and
    the thread belongs to a project with an approved, unrevoked entry.
    """
    project_id = project_context.get("project_id") if isinstance(project_context, Mapping) else None
    if not user_id or not isinstance(project_id, str) or not project_id:
        return None

    def load() -> dict[str, Any] | None:
        entry = HarnessSearchStore().active_harness(user_id, project_id)
        if entry is None:
            return None
        tree = entry["harness"]
        skills_dir = get_paths().sandbox_uploads_dir(thread_id, user_id=user_id) / overlay.SKILLS_UPLOAD_SUBDIR
        if skills_dir.exists():
            shutil.rmtree(skills_dir)
        for name in surface.skill_names(tree):
            path = skills_dir / name / "SKILL.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(tree[surface.skill_path(name)], encoding="utf-8", newline="\n")
        return overlay.build_payload(tree, label=f"approved:{entry['lesson_id']}")

    try:
        return await asyncio.to_thread(load)
    except Exception:
        # A broken library entry must not block the user's run.
        logger.exception("Could not load the approved harness for project %s", project_id)
        return None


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
    ) -> None:
        self._runs = runs
        self._run_store = run_store
        self._user_id = user_id
        self._experiment_id = experiment_id
        self._seed_dir = seed_dir
        self._settings = settings
        self._context = dict(run_context or {})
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

    async def _messages(self, thread_id: str) -> list[dict[str, Any]]:
        try:
            state = await self._runs.get_state(thread_id=thread_id)
        except AgentRunError:
            return []
        messages = (state.get("values") or {}).get("messages") or []
        return [m for m in messages if isinstance(m, dict)]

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
        messages = await self._messages(thread_id)
        view.final_text = _final_text(messages)[:8000]
        view.changed = await asyncio.to_thread(evidence.changed_files, self._seed_dir, user_data)
        return Rollout(view=view, user_data_dir=user_data, messages=messages)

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
                    context=self._context,
                    recursion_limit=self._settings.session_recursion_limit,
                    idempotency_key=f"{self._experiment_id}:{thread_id}:{attempt}",
                )
            )
            status, stop_reason = await self._wait(thread_id, run.run_id)
        except AgentRunError as exc:
            return SessionReply(text="", context_dir=context_dir, handle=(thread_id, attempt), seconds=time.monotonic() - started, ok=False, error=f"{exc.status_code}: {exc}", thread_id=thread_id)
        text = _final_text(await self._messages(thread_id))
        ok = status == "success"
        error = "" if ok else f"session ended {status}" + (f" ({stop_reason})" if stop_reason else "")
        return SessionReply(text=text, context_dir=context_dir, handle=(thread_id, attempt), seconds=time.monotonic() - started, ok=ok, error=error, thread_id=thread_id)

    async def session(self, label: str, message: str, context_root: Path) -> SessionReply:
        thread_id = await self._thread("session", label)
        target = self._user_data(thread_id) / "workspace" / "context"
        await asyncio.to_thread(shutil.copytree, context_root, target, dirs_exist_ok=True)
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
        self._swept: set[str] = set()

    def _sweep(self, user_id: str) -> None:
        if user_id not in self._swept:
            self._swept.add(user_id)
            if self._task is None or self._task.done():
                self.store.interrupt_unfinished(user_id)

    def get(self, user_id: str, experiment_id: str) -> dict[str, Any] | None:
        self._sweep(user_id)
        return self.store.get_experiment(user_id, experiment_id)

    def list(self, user_id: str) -> list[dict[str, Any]]:
        self._sweep(user_id)
        return self.store.list_experiments(user_id)

    @property
    def busy(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(
        self,
        runs: Any,
        *,
        user_id: str,
        source_thread_id: str,
        project_id: str | None,
        task: str,
        k: int,
        run_context: Mapping[str, Any] | None = None,
        policy_projects: list[str] | None = None,
        confirm_tasks: list[str] | None = None,
        run_store: Any = None,
    ) -> dict[str, Any]:
        self._sweep(user_id)
        if self.busy:
            raise RuntimeError("Another harness search experiment is running; wait for it or cancel it")
        settings = get_app_config().harness_search
        experiment_id = new_id("hx")
        work_dir = self.store.experiment_dir(user_id, experiment_id)
        seed_dir = work_dir / "seed"
        source = get_paths().sandbox_user_data_dir(source_thread_id, user_id=user_id)
        seed = await asyncio.to_thread(evidence.snapshot_seed, source, seed_dir)
        base = self.store.active_harness(user_id, project_id)
        record: dict[str, Any] = {
            "experiment_id": experiment_id,
            "state": "queued",
            "source_thread_id": source_thread_id,
            "project_id": project_id,
            "task": task,
            "k": k,
            "confirm_rollouts": settings.confirm_rollouts,
            "confirm_tasks": list(confirm_tasks or []),
            "run_context": dict(run_context or {}),
            "seed": seed,
            "base_lesson_id": base["lesson_id"] if base else None,
            "created_at": now(),
        }
        self.store.save_experiment(user_id, record)
        driver = AgentRunsDriver(runs, user_id=user_id, experiment_id=experiment_id, seed_dir=seed_dir, settings=settings, run_context=run_context, project_id=project_id, policy_projects=policy_projects, run_store=run_store)
        library = [{key: entry[key] for key in ("lesson_id", "harness", "experience", "diff")} for entry in self.store.lessons(user_id, project_id=project_id) if entry.get("status") == "approved"]
        experiment = Experiment(
            driver=driver,
            work_dir=work_dir,
            task=task,
            k=k,
            base_tree=base["harness"] if base else {},
            seed_dir=seed_dir,
            library=library,
            confirm_rollouts=settings.confirm_rollouts,
            confirm_tasks=confirm_tasks or (),
            deadline=time.monotonic() + settings.max_experiment_seconds,
            on_progress=lambda result: self._save_progress(user_id, experiment_id, result),
        )
        self._current = (user_id, experiment_id)
        self._task = asyncio.create_task(self._run(user_id, experiment_id, experiment), name=f"harness-search-{experiment_id}")
        return record

    async def _save_progress(self, user_id: str, experiment_id: str, result: dict[str, Any]) -> None:
        record = self.store.get_experiment(user_id, experiment_id) or {}
        record.update(result=result, state="running")
        await asyncio.to_thread(self.store.save_experiment, user_id, record)

    async def _run(self, user_id: str, experiment_id: str, experiment: Experiment) -> None:
        record = self.store.get_experiment(user_id, experiment_id) or {}
        record.update(state="running", started_at=now())
        self.store.save_experiment(user_id, record)
        try:
            result = await experiment.run()
            record = self.store.get_experiment(user_id, experiment_id) or record
            record.update(result=result, state="succeeded" if result.get("outcome") == "completed" else "failed", error=result.get("error"), finished_at=now())
            if result.get("outcome") == "completed" and not result.get("chosen_is_base"):
                reflection = result.get("reflection") or {}
                entry = self.store.propose_lesson(
                    user_id,
                    project_id=record.get("project_id"),
                    experiment_id=experiment_id,
                    harness=result["chosen_harness"],
                    base_harness=experiment.base_tree,
                    experience=reflection.get("experience") or {},
                    evidence={
                        "chosen": result["chosen"],
                        "selection": result.get("selection"),
                        "edits": reflection.get("edits", ""),
                        "names_rollout_files": result["stages"][result["chosen"]]["names_rollout_files"],
                    },
                )
                record["lesson_id"] = entry["lesson_id"]
        except asyncio.CancelledError:
            record = self.store.get_experiment(user_id, experiment_id) or record
            record.update(state="cancelled", finished_at=now())
            raise
        except Exception as exc:
            logger.exception("Harness search experiment %s failed", experiment_id)
            record = self.store.get_experiment(user_id, experiment_id) or record
            record.update(state="failed", error=f"{type(exc).__name__}: {exc}"[:1000], finished_at=now())
        finally:
            self.store.save_experiment(user_id, record)
            self._current = None

    async def cancel(self, user_id: str, experiment_id: str) -> bool:
        if self._current != (user_id, experiment_id) or self._task is None or self._task.done():
            return False
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        return True


def get_harness_search_service(app: Any) -> HarnessSearchService:
    service = getattr(app.state, "harness_search", None)
    if service is None:
        service = HarnessSearchService()
        app.state.harness_search = service
    return service
