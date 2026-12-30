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
import json
import logging
import shutil
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from vassilflow_extension_api.agent_runs import AgentRunError

from app.gateway import conversation_delivery
from app.gateway.conversation_delivery import ResultUnavailableError
from app.gateway.extension_agent_runs import start_when_free
from vassilflow.agents.step_role import EDIT_STEP, INSPECT_STEP
from vassilflow.config.app_config import get_app_config
from vassilflow.config.paths import get_paths
from vassilflow.harness_search import costs, evidence, overlay, product, surface
from vassilflow.harness_search.loop import Experiment, Plan, Rollout, SessionReply
from vassilflow.harness_search.selection import RunView
from vassilflow.harness_search.store import NO_PROJECT, HarnessSearchStore, new_id, now, setup_of
from vassilflow.models.reasoning import resolve_reasoning_contract, resolve_reasoning_request
from vassilflow.utils.file_io import await_drained

logger = logging.getLogger(__name__)

# How often a run with a cap is looked at. The host writes a running run's use every five seconds.
_CAP_POLL_SECONDS = 5
# Free space that must be left after every copy of the frozen files was made.
_MIN_FREE_BYTES = 1024 * 1024 * 1024
_TERMINAL = ("success", "error", "timeout", "interrupted", "waiting_for_input")
THREAD_ROLE_KEY = "harness_search_role"
THREAD_EXPERIMENT_KEY = "harness_search_experiment"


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


class IncompleteResultError(Exception):
    """The host's checks found this result unfinished or broken. Its owner has to say that they want it anyway."""

    def __init__(self, label: str, problems: Sequence[Mapping[str, str]]) -> None:
        super().__init__(f"{label} is not a whole result: {product.describe(problems)}")
        self.problems = [dict(problem) for problem in problems]


class ExperimentBusyError(Exception):
    """The experiment still runs, or its result is being delivered or removed."""


class DiskSpaceError(ValueError):
    """The copies that an experiment makes do not fit on the disk."""


def results_dir(experiment_dir: Path, label: str) -> Path:
    """The frozen changes of one rollout; its thread may be edited or deleted later."""
    return experiment_dir / "results" / label


def copies(mode: str, k: int) -> int:
    """Threads and results that hold a copy of the frozen files at the end of an experiment."""
    rollouts, sessions = (2 * k + 1, k + 2) if mode == "focused" else (4 * k, 3 * k + 2)
    return 2 * rollouts + sessions


def ending_state(outcome: str) -> str:
    """``succeeded`` only when there is a result to offer. A run that ended is not yet an answer."""
    return "succeeded" if outcome == "completed" else "failed"


def _undecided(label: str | None = None) -> Callable[[Mapping[str, Any]], None]:
    """A check that no decision on the experiment stands, or is half made for another result than ``label``."""

    def check(record: Mapping[str, Any]) -> None:
        if record.get("decision"):
            raise ResultUnavailableError("A decision on this experiment was already made")
        begun = record.get("delivering")
        if begun and begun != label:
            raise ResultUnavailableError(f"Accepting {begun} did not finish. Accept it again to complete it.")

    return check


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
        roles: Mapping[str, Mapping[str, Any]] | None = None,
        limits: costs.Limits | None = None,
        light_sessions: bool = False,
        components: frozenset[str] = surface.NO_COMPONENTS,
        config: Any = None,
    ) -> None:
        self._runs = runs
        self._config = config
        self._limits = limits or costs.Limits()
        self._light = light_sessions
        self._components = components
        # Every run of the experiment, the ones that failed or were cancelled too.
        self.costs: list[costs.RunCost] = []
        # What a run that still goes on has used, by its run id.
        self._using: dict[str, tuple[int, int]] = {}
        self._events = event_store
        self._run_store = run_store
        self._user_id = user_id
        self._experiment_id = experiment_id
        self._seed_dir = seed_dir
        self._settings = settings
        self._context = dict(run_context or {})
        self._contexts = {role: self._role_context(role, editor_model, (roles or {}).get(role) or {}) for role in costs.ROLES}
        self._project_id = project_id
        self._policy_projects = policy_projects or []

    def _user_data(self, thread_id: str) -> Path:
        return get_paths().sandbox_user_data_dir(thread_id, user_id=self._user_id)

    async def _thread(self, role: str, label: str) -> str:
        return await self._runs.create_thread(policy_projects=self._policy_projects, metadata={THREAD_ROLE_KEY: role, THREAD_EXPERIMENT_KEY: self._experiment_id, "harness_search_label": label})

    def _role_context(self, role: str, editor_model: str | None, wanted: Mapping[str, Any]) -> dict[str, Any]:
        """The run settings of a role: its own, then the editor's model, then those of the request."""
        context = dict(self._context)
        if editor_model and role != costs.EXECUTOR:
            context["model_name"] = editor_model
        if wanted.get("model"):
            context["model_name"] = wanted["model"]
        context |= {key: wanted[key] for key in ("reasoning_effort", "thinking_enabled") if wanted.get(key) is not None}
        return context

    def cap_reached(self) -> str | None:
        """The cap that the experiment has passed, with the runs that still go on counted in."""
        tokens = sum(cost.total or 0 for cost in self.costs) + sum(used for used, _ in self._using.values())
        calls = sum(cost.calls for cost in self.costs) + sum(made for _, made in self._using.values())
        return self._limits.experiment_reached(tokens, calls)

    async def _over_cap(self, thread_id: str, run_id: str) -> str | None:
        used = self._using[run_id] = await self._usage(thread_id, run_id)
        return self._limits.run_reached(*used) or self.cap_reached()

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
                    run = await self._runs.wait(thread_id=thread_id, run_id=run_id, timeout=min(remaining, _CAP_POLL_SECONDS if self._limits.any else 600))
                except TimeoutError:
                    if self._limits.any and (cap := await self._over_cap(thread_id, run_id)):
                        await self._runs.cancel_and_drain(thread_id=thread_id, run_id=run_id)
                        return "interrupted", cap
                    continue
                if run.status in _TERMINAL:
                    return run.status, run.stop_reason
        except asyncio.CancelledError:
            # The experiment was cancelled; its run would go on and spend tokens.
            try:
                await self._runs.cancel_and_drain(thread_id=thread_id, run_id=run_id, timeout=10)
            except AgentRunError:
                logger.warning("Could not cancel harness search run %s", run_id)
            raise
        finally:
            self._using.pop(run_id, None)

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

    async def _usage(self, thread_id: str, run_id: str) -> tuple[int, int]:
        """The run's token total and model calls as the host counts them, or zeros when this deployment keeps none."""
        if not hasattr(self._run_store, "thread_usage"):
            return 0, 0
        usage = await self._run_store.thread_usage([thread_id], user_id=self._user_id)
        return next(((int(run["total_tokens"]), int(run.get("llm_calls") or 0)) for run in usage.get(thread_id, ()) if run["run_id"] == run_id), (0, 0))

    async def _model_calls(self, thread_id: str, run_id: str) -> list[dict[str, Any]]:
        """Every model call that the event log holds for the run, the failed ones too."""
        if self._events is None:
            return []
        rows: list[dict[str, Any]] = []
        after = 0
        while page := await self._events.list_events(thread_id, run_id, event_types=["llm.ai.response", "llm.error"], limit=500, after_seq=after, user_id=self._user_id):
            after = page[-1]["seq"]
            for event in page:
                metadata, content = event.get("metadata") or {}, event.get("content")
                # An answer that later input replaced is logged a second time, without a call of its own.
                if metadata.get("adjusted_by_input") or not metadata.get("langchain_run_id"):
                    continue
                rows.append(costs.call_row(metadata, tool_calls=len(content.get("tool_calls") or []) if isinstance(content, Mapping) else 0))
        return rows

    def _effective(self, cost: costs.RunCost) -> None:
        """Compare what was asked for with what ran, and say why they differ."""
        reasons = []
        if cost.requested_model and cost.effective_model and cost.requested_model != cost.effective_model:
            reasons.append(f"asked for model {cost.requested_model}, the host used {cost.effective_model}")
        model = self._config.get_model_config(cost.effective_model or cost.requested_model) if self._config is not None and (cost.effective_model or cost.requested_model) else None
        if model is not None:
            context = self._contexts[cost.role]
            contract = resolve_reasoning_contract(model)
            settled = resolve_reasoning_request(contract, thinking_enabled=bool(context.get("thinking_enabled", True)), reasoning_effort=cost.requested_effort)
            cost.effective_effort = settled.reasoning_effort if contract.source == "contract" else cost.requested_effort
            # Thinking that nobody asked for is no wish that was changed.
            if changed := [name for name in settled.adjustments if "thinking_enabled" in context or not name.startswith("thinking")]:
                reasons.append(f"the model's reasoning settings changed the request: {', '.join(changed)}")
        cost.fallback = "; ".join(reasons) or None

    async def _account(self, role: str, label: str, attempt: int, thread_id: str, run_id: str, status: str, seconds: float) -> costs.RunCost:
        """Note what one run spent. Bookkeeping never costs the run its result.

        A session and the rollout of its harness share a label, so the caller names the role.
        """
        context = self._contexts[role]
        cost = costs.RunCost(label=label, role=role, attempt=attempt, thread_id=thread_id, run_id=run_id, status=status, seconds=round(seconds, 3), requested_model=context.get("model_name"), requested_effort=context.get("reasoning_effort"))
        self.costs.append(cost)
        if not run_id:
            return cost
        try:
            rows = costs.add_calls(cost, await self._model_calls(thread_id, run_id), recorded_total=(await self._usage(thread_id, run_id))[0])
            try:
                cost.effective_model = (await self._runs.configuration_evidence(thread_id=thread_id, run_id=run_id)).get("model")
            except AgentRunError:
                pass
            self._effective(cost)
            if any(row["status"] == "fallback" for row in rows):
                cost.fallback = "; ".join(filter(None, [cost.fallback, "a model call failed and the host's fallback answered"]))
            await asyncio.to_thread(self._log_calls, cost, rows)
        except Exception:
            logger.warning("Could not read what harness search run %s spent", run_id, exc_info=True)
        return cost

    def _log_calls(self, cost: costs.RunCost, rows: Sequence[Mapping[str, Any]]) -> None:
        """One line per model call, for a check of the totals. No text of any message."""
        with (self._seed_dir.parent / "calls.jsonl").open("a", encoding="utf-8", newline="\n") as handle:
            for row in rows:
                handle.write(json.dumps({"experiment": self._experiment_id, "label": cost.label, "role": cost.role, "attempt": cost.attempt, "run_id": cost.run_id, **row}, ensure_ascii=False) + "\n")

    async def rollout(self, label: str, tree: surface.Tree, task: str) -> Rollout:
        thread_id = await self._thread("rollout", label)
        user_data = self._user_data(thread_id)
        await asyncio.to_thread(evidence.seed_thread, self._seed_dir, user_data, tree)
        view = RunView(label=label, thread_id=thread_id)
        started = time.monotonic()
        try:
            run = await self._runs.start_harness_run(
                thread_id=thread_id,
                input=_user_message(task),
                harness_overlay=overlay.build_payload(tree, label=f"{self._experiment_id}:{label}", components=self._components),
                context=self._contexts[costs.EXECUTOR],
                recursion_limit=self._settings.rollout_recursion_limit,
                idempotency_key=f"{self._experiment_id}:{label}",
                project_tests=self._project_id,
            )
            view.run_id = run.run_id
            view.status, view.stop_reason = await self._wait(thread_id, run.run_id)
            await self._runs.settle(thread_id=thread_id, run_id=run.run_id)
            view.verification = await self._runs.run_verification(thread_id=thread_id, run_id=run.run_id)
        except AgentRunError as exc:
            view.status, view.error = "error", f"{exc.status_code}: {exc}"
        except asyncio.CancelledError:
            await self._account_cancelled(costs.EXECUTOR, label, 1, thread_id, view.run_id, time.monotonic() - started)
            raise
        view.tokens = (await self._account(costs.EXECUTOR, label, 1, thread_id, view.run_id, view.status, time.monotonic() - started)).total or 0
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

    async def _account_cancelled(self, role: str, label: str, attempt: int, thread_id: str, run_id: str, seconds: float) -> None:
        """A cancelled run has spent tokens too. Its last events are written while it ends."""
        try:
            async with asyncio.timeout(15):
                await self._account(role, label, attempt, thread_id, run_id, "interrupted", seconds)
        except Exception:
            logger.warning("Could not read what the cancelled harness search run %s spent", run_id)

    async def _session_run(self, label: str, thread_id: str, message: str, attempt: int) -> SessionReply:
        role, run_id = costs.session_role(label), ""
        handle = (label, thread_id, attempt)
        step_role = (EDIT_STEP if role in ("inv", "dom", "compose") else INSPECT_STEP) if self._light else None
        context_dir = self._user_data(thread_id) / "workspace" / "context"
        started = time.monotonic()
        try:
            # A follow-up uses the thread of the session that just ended.
            run = await start_when_free(
                lambda: self._runs.start_harness_run(
                    thread_id=thread_id,
                    input=_user_message(message),
                    harness_overlay=overlay.build_payload({}, label="session"),
                    context=self._contexts[role],
                    recursion_limit=self._settings.session_recursion_limit,
                    idempotency_key=f"{self._experiment_id}:{thread_id}:{attempt}",
                    step_role=step_role,
                )
            )
            run_id = run.run_id
            status, stop_reason = await self._wait(thread_id, run_id)
            await self._runs.settle(thread_id=thread_id, run_id=run_id)
        except asyncio.CancelledError:
            await self._account_cancelled(role, label, attempt, thread_id, run_id, time.monotonic() - started)
            raise
        except AgentRunError as exc:
            await self._account(role, label, attempt, thread_id, run_id, "error", time.monotonic() - started)
            return SessionReply(text="", context_dir=context_dir, handle=handle, seconds=time.monotonic() - started, ok=False, error=f"{exc.status_code}: {exc}", thread_id=thread_id)
        await self._account(role, label, attempt, thread_id, run_id, status, time.monotonic() - started)
        text = _final_text([m for m in (await self._state(thread_id)).get("messages") or [] if isinstance(m, dict)])
        ok = status == "success"
        error = "" if ok else f"session ended {status}" + (f" ({stop_reason})" if stop_reason else "")
        return SessionReply(text=text, context_dir=context_dir, handle=handle, seconds=time.monotonic() - started, ok=ok, error=error, thread_id=thread_id)

    async def session(self, label: str, message: str, context_root: Path) -> SessionReply:
        thread_id = await self._thread("session", label)
        target = self._user_data(thread_id) / "workspace" / "context"

        def place() -> None:
            # Moved, not copied: the session's thread keeps the evidence it read.
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(context_root, target)
            evidence.copy_source(self._seed_dir, target / "source")

        await asyncio.to_thread(place)
        return await self._session_run(label, thread_id, message, 1)

    async def follow_up(self, handle: Any, message: str) -> SessionReply:
        label, thread_id, attempt = handle
        return await self._session_run(label, thread_id, message, attempt + 1)


class HarnessSearchService:
    """One experiment at a time per Gateway process: rollouts share the model servers."""

    def __init__(self, store: HarnessSearchStore | None = None) -> None:
        self.store = store or HarnessSearchStore()
        self._task: asyncio.Task | None = None
        self._current: tuple[str, str] | None = None
        self._starting = False
        self._swept: set[str] = set()
        self._saving = asyncio.Lock()
        # Experiments whose result is being delivered, or that are being deleted.
        self._held: set[str] = set()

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
        **options: Any,
    ) -> dict[str, Any]:
        """Start one experiment. ``options`` are those of ``_begin`` that have a default there."""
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
                **options,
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
        profile: str | None = None,
        roles: Mapping[str, Mapping[str, Any]] | None = None,
        required_files: Sequence[str] = (),
        prompt_wording: str = "evidence",
        reflect: bool = True,
        limits: costs.Limits | None = None,
        library: str = "read_write",
        library_tag: str | None = None,
        plan_changes: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._sweep(user_id)
        config = get_app_config()
        settings = config.harness_search
        profile = profile or settings.profile
        plan = self._plan(config, profile, wording=prompt_wording, reflect=reflect, **(plan_changes or {}))
        roles = {role: dict(wanted) for role, wanted in (roles if roles is not None else {role: own.model_dump(exclude_none=True) for role, own in settings.roles.items()}).items()}
        limits = limits or costs.Limits(settings.max_run_tokens, settings.max_run_calls, settings.max_experiment_tokens, settings.max_experiment_calls)
        light = settings.light_sessions if settings.light_sessions is not None else profile == "optimized"
        required = [product.required_path(path) for path in required_files]
        setup = setup_of(profile=profile, mode=mode, k=k, model=(roles.get(costs.EXECUTOR) or {}).get("model") or (run_context or {}).get("model_name"), tag=library_tag)
        experiment_id = new_id("hx")
        work_dir = self.store.experiment_dir(user_id, experiment_id)
        seed_dir = work_dir / "seed"
        source = get_paths().sandbox_user_data_dir(source_thread_id, user_id=user_id)
        seed = await asyncio.to_thread(evidence.snapshot_seed, source, seed_dir)
        needed, free = seed["bytes"] * copies(mode, k) + _MIN_FREE_BYTES, shutil.disk_usage(work_dir).free
        if free < needed:
            await asyncio.to_thread(shutil.rmtree, work_dir, ignore_errors=True)
            raise DiskSpaceError(f"The experiment needs about {needed // 1024**2} MB for its copies and the disk has {free // 1024**2} MB free")
        record: dict[str, Any] = {
            "experiment_id": experiment_id,
            "state": "queued",
            "source_thread_id": source_thread_id,
            "project_id": project_id,
            "task": task,
            "k": k,
            "mode": mode,
            "profile": profile,
            "roles": roles,
            "required_files": required,
            "limits": asdict(limits),
            "light_sessions": light,
            "library": library,
            "setup": setup,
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
            roles=roles,
            limits=limits,
            light_sessions=light,
            components=plan.components,
            config=config,
        )
        lessons = await asyncio.to_thread(self._library, user_id, project_id, policy_projects, setup if settings.library_scope == "setup" or library_tag else None, record["created_at"]) if library != "off" else []
        experiment = Experiment(
            driver=driver,
            work_dir=work_dir,
            task=task,
            k=k,
            mode=mode,
            plan=plan,
            required=required,
            seed_dir=seed_dir,
            library=lessons,
            max_parallel=settings.max_parallel,
            deadline=time.monotonic() + settings.max_experiment_seconds,
            on_progress=lambda result: self._update(user_id, experiment_id, result=result),
            spent=lambda: driver.costs,
            cap_reached=driver.cap_reached,
        )
        self._current = (user_id, experiment_id)
        self._task = asyncio.create_task(self._run(user_id, record, experiment), name=f"harness-search-{experiment_id}")
        return record

    @staticmethod
    def _plan(config: Any, profile: str, **changes: Any) -> Plan:
        """The plan of a profile with the operator's choices. Scripts count only with an environment to run them in."""
        settings = config.harness_search
        allowed = set(settings.components)
        if config.project_checks.image(settings.script_environment) is None:
            allowed.discard(surface.SCRIPTS)
        own = {name: getattr(settings, name) for name in ("reuse_unchanged", "stop_when_verified", "stop_when_identical")} if profile == "optimized" else {}
        return Plan.of(profile, **{"components": frozenset(allowed), **own, **changes})

    def _library(self, user_id: str, project_id: str | None, policy_projects: list[str], setup: Mapping[str, Any] | None = None, before: str | None = None) -> list[dict[str, Any]]:
        """The project's lessons from before this experiment, without those whose text has a data policy that it does not follow."""
        return [entry for entry in self.store.lessons(user_id, project_id=project_id or NO_PROJECT, setup=setup, before=before) if set(entry.get("policy_projects") or []) <= set(policy_projects)]

    async def _run(self, user_id: str, record: Mapping[str, Any], experiment: Experiment) -> None:
        experiment_id = record["experiment_id"]
        ending: dict[str, Any] = {}
        try:
            await self._update(user_id, experiment_id, state="running", started_at=now())
            result = await experiment.run()
            ending = {"state": ending_state(result["outcome"]), "error": result.get("error"), "result": result}
            if (experience := (result.get("reflection") or {}).get("experience")) and record["library"] == "read_write":
                ending["lesson_id"] = await asyncio.to_thread(self._keep_lesson, user_id, record, result, experience, experiment.plan.components)
        except asyncio.CancelledError:
            ending = {"state": "cancelled"}
            if experiment.spent is not None and (spent := experiment.spent()):
                # What was spent until then stays on the record.
                ending["result"] = {**experiment.result, "cost": costs.summary(spent)}
            raise
        except Exception as exc:
            logger.exception("Harness search experiment %s failed", experiment_id)
            ending.update(state="failed", error=f"{type(exc).__name__}: {exc}"[:1000])
        finally:
            self._current = None
            await self._update(user_id, experiment_id, **ending, finished_at=now())

    def _keep_lesson(self, user_id: str, record: Mapping[str, Any], result: Mapping[str, Any], experience: Mapping[str, str], components: frozenset[str]) -> str | None:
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
                setup=record["setup"],
                components=components,
                method=result["selection"]["method"],
                compared=result["selection"]["compared"],
                verified=result["rollouts"][result["chosen"]]["verified"],
                components_used=result["rollouts"][result["chosen"]]["components"],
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
        # An equal harness was not run again; its files are those of the first run.
        result = results_dir(folder, view.get("reused") or label)
        if view["changed"] and not evidence.result_is_whole(view["changed"], view.get("deleted") or [], result):
            raise ResultUnavailableError(f"The files of {label} are no longer complete")
        return record, view, result, folder / "seed"

    def awaiting_decision(self, user_id: str) -> list[dict[str, Any]]:
        """Experiments that wait for their owner: a result is offered, or the selector failed and valid ones are left to compare."""

        def waits(result: Mapping[str, Any]) -> bool:
            return bool(result.get("chosen") or (result.get("outcome") == "selection_failed" and result.get("candidates")))

        # Records without a mode are of the earlier version, which had nothing to accept.
        return [record for record in self.list(user_id) if record.get("mode") and not record.get("decision") and waits(record.get("result") or {})]

    @contextmanager
    def _hold(self, experiment_id: str) -> Iterator[None]:
        """Keep a delivery and a deletion of one experiment apart."""
        if experiment_id in self._held:
            raise ExperimentBusyError("This experiment is being changed; try again in a moment")
        self._held.add(experiment_id)
        try:
            yield
        finally:
            self._held.discard(experiment_id)

    async def delete(self, request: Any, user_id: str, experiment_id: str) -> None:
        """Remove an experiment, its copies and results, and the threads of its runs.

        The source conversation, what was delivered there, and the lesson stay.
        A thread that cannot be deleted stops the deletion, and the same call
        goes on from there.
        """
        from fastapi import HTTPException

        from app.gateway.routers.threads import delete_thread_data

        with self._hold(experiment_id):
            record = await asyncio.to_thread(self.get, user_id, experiment_id)
            if record is None:
                raise KeyError(experiment_id)
            if record["state"] in ("queued", "running"):
                raise ExperimentBusyError("Stop the experiment before deleting it")
            threads = request.app.state.thread_store
            for row in await threads.search(metadata={THREAD_EXPERIMENT_KEY: experiment_id}, limit=1000, user_id=user_id):
                try:
                    await delete_thread_data(thread_id=row["thread_id"], request=request)
                except HTTPException as exc:
                    if exc.status_code == 409:
                        raise ExperimentBusyError(f"A run of this experiment could not be deleted: {exc.detail}") from exc
                    if exc.status_code != 404:
                        raise
            await asyncio.to_thread(self.store.delete_experiment, user_id, experiment_id)

    async def decline(self, user_id: str, experiment_id: str) -> dict[str, Any]:
        """Note that the owner keeps the conversation as it is."""
        if await asyncio.to_thread(self.get, user_id, experiment_id) is None:
            raise KeyError(experiment_id)
        return await self._update(user_id, experiment_id, check=_undecided(), decision={"action": "declined", "at": now()})

    async def deliver(self, request: Any, user_id: str, experiment_id: str, label: str, *, incomplete: bool = False) -> dict[str, Any]:
        """Put one result into the source conversation: its file changes, and the request and answer as a turn.

        The conversation may have moved on. A file that changed there since the
        freeze, and differs from the result, stops the delivery before anything
        is written. What is replaced is kept in the experiment's folder. A
        delivery that broke off is completed by accepting the same result again.
        A result that the host's checks found wanting needs ``incomplete``: its
        owner saw what is wrong with it and takes it anyway.
        """
        record, view, result_dir, seed_dir = await asyncio.to_thread(self.rollout, user_id, experiment_id, label)
        if not (view["changed"] or view["final_text"].strip()):
            raise ResultUnavailableError(f"{label} left no result")
        # A record from before these checks has no verdict to go by.
        if view.get("product", product.VALID) != product.VALID and not incomplete:
            raise IncompleteResultError(label, view.get("problems") or [])
        # Once begun it runs to its end or undoes itself, whatever happens to the caller.
        return await await_drained(self._held_delivery(request, user_id, record, view, result_dir, seed_dir))

    async def _held_delivery(self, request: Any, user_id: str, record: Mapping[str, Any], *result: Any) -> dict[str, Any]:
        with self._hold(record["experiment_id"]):
            return await self._deliver(request, user_id, record, *result)

    async def _deliver(self, request: Any, user_id: str, record: Mapping[str, Any], view: Mapping[str, Any], result_dir: Path, seed_dir: Path) -> dict[str, Any]:
        experiment_id, label = record["experiment_id"], view["label"]
        messages = [HumanMessage(content=record["task"], id=f"{experiment_id}-{label}-request")]
        if view["final_text"].strip():
            messages.append(AIMessage(content=view["final_text"], id=f"{experiment_id}-{label}-answer"))
        kept = self.store.experiment_dir(user_id, experiment_id) / "replaced"
        result = conversation_delivery.Result(node="harness_search", messages=lambda _: messages, changed=view["changed"], files=result_dir, seed=seed_dir, kept=kept, artifacts=view.get("artifacts") or [])
        return await conversation_delivery.deliver(
            request,
            user_id,
            record["source_thread_id"],
            result,
            begin=lambda: self._update(user_id, experiment_id, check=_undecided(label), delivering=label),
            undone=lambda: self._update(user_id, experiment_id, delivering=None),
            finish=lambda _: self._update(user_id, experiment_id, delivering=None, decision={"action": "accepted", "label": label, "files": view["changed"], "at": now()}),
        )


def get_harness_search_service(app: Any) -> HarnessSearchService:
    service = getattr(app.state, "harness_search", None)
    if service is None:
        service = HarnessSearchService()
        app.state.harness_search = service
    return service
