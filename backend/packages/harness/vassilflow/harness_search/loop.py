# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# Modified for VassilFlow from harness2/core/recursion.py (_run_stage,
# run_parallel and run_sequential), harness2/core/schedule.py (run_task) and
# harness2/core/selection.py (run_selection and reflect_adoption): rollouts and
# sessions are VassilFlow runs behind a driver, a rejected proposal is retried
# in its own session, and one width bounds every concurrent phase.

"""Improve one request: Propose, Probe and Compose around its own runs.

1. Roll the unmodified harness ``k`` times on fresh copies of the frozen files.
2. Parallel recursion: ``k`` INV and ``k`` DOM sessions each edit the harness
   from the base evidence, each candidate is rolled once, and ``k`` sessions
   each compose one final harness from all of them, which is rolled once.
   Sequential recursion: ``k`` rounds of one INV, one DOM and one composition,
   each round editing the harness the round before composed.
3. The finals are the results. With ``k = 1`` there is one, and it is the
   answer; otherwise a session that sees only what they produced, under
   anonymous ids, picks one. Neither cost nor a comparison with the base run
   takes part.
4. A reflection session records what each edit did and at most one lesson for
   later requests of the project.

An invalid proposal gets one retry and then inherits the harness it edited, so
every step always has a harness to run.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol, TypeVar

from vassilflow.harness_search import evidence, prompts, selection, surface, trajectory
from vassilflow.harness_search.ledger import Ledger

STAGE_ATTEMPTS = 2
Mode = Literal["parallel", "sequential"]
_T = TypeVar("_T")


class BudgetExhaustedError(RuntimeError):
    """The experiment's wall-time budget ran out before a step started."""


class NoBaseRunError(RuntimeError):
    """No run of the unmodified harness did any work, so there is no evidence to learn from."""


@dataclass
class Rollout:
    view: selection.RunView
    user_data_dir: Path
    messages: list[dict[str, Any]] = field(default_factory=list)

    @property
    def worked(self) -> bool:
        return any(message.get("type") in ("ai", "assistant") for message in self.messages)


@dataclass
class SessionReply:
    text: str
    context_dir: Path
    handle: Any = None
    seconds: float = 0.0
    ok: bool = True
    error: str = ""
    thread_id: str = ""


class Driver(Protocol):
    """How the loop reaches real runs. The Gateway implements it with AgentRuns.

    ``session`` gives the agent a copy of ``context_root`` with the frozen
    project as ``source/`` in it.
    """

    async def rollout(self, label: str, tree: surface.Tree, task: str) -> Rollout: ...

    async def session(self, label: str, message: str, context_root: Path) -> SessionReply: ...

    async def follow_up(self, handle: Any, message: str) -> SessionReply: ...


@dataclass
class Stage:
    label: str
    dim: str
    tree: surface.Tree
    kept_base: bool = False
    fell_back: bool = False
    error: str = ""
    attempts: int = 0
    notes: str = ""
    seconds: float = 0.0
    thread_id: str = ""

    @property
    def decision(self) -> str:
        return self.notes or self.error

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "dim": self.dim,
            "kept_base": self.kept_base,
            "fell_back": self.fell_back,
            "error": self.error[:600],
            "attempts": self.attempts,
            "notes": self.notes[:4000],
            "seconds": round(self.seconds, 3),
            "thread_id": self.thread_id,
            "diff": surface.diff_summary({}, self.tree),
            "harness": self.tree,
        }


class Experiment:
    def __init__(
        self,
        *,
        driver: Driver,
        work_dir: Path,
        task: str,
        k: int,
        seed_dir: Path,
        mode: Mode = "parallel",
        library: Sequence[Mapping[str, Any]] = (),
        max_parallel: int = 1,
        deadline: float | None = None,
        on_progress: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> None:
        self.driver = driver
        self.work_dir = work_dir
        self.task = task
        self.k = int(k)
        self.seed_dir = seed_dir
        self.mode = mode
        self.library = list(library)
        self.max_parallel = max(1, int(max_parallel))
        self.deadline = deadline
        self.on_progress = on_progress
        # Every request starts from the unmodified agent. What earlier requests
        # taught reaches this one only as reading material for the proposers.
        self.base_tree: surface.Tree = {}
        self.base_labels = [f"base{i}" for i in range(1, self.k + 1)]
        self.ledger = Ledger(k=self.k)
        self.rollouts: dict[str, Rollout] = {}
        self.stages: dict[str, Stage] = {}
        self.result: dict[str, Any] = {"k": self.k, "mode": mode, "step": "queued"}
        self._saving = asyncio.Lock()

    # -- bookkeeping -------------------------------------------------------------

    def _check_budget(self, step: str) -> None:
        if self.deadline is not None and time.monotonic() >= self.deadline:
            raise BudgetExhaustedError(f"the experiment's time budget ran out before {step}")

    async def _progress(self, step: str) -> None:
        async with self._saving:
            self.result["step"] = step
            self.result["rollouts"] = {label: r.view.to_dict() for label, r in self.rollouts.items()}
            self.result["stages"] = {label: stage.to_dict() for label, stage in self.stages.items()}
            self.result["ledger"] = self.ledger.to_dict()
            if self.on_progress is not None:
                await self.on_progress(dict(self.result))

    async def _phase(self, jobs: Sequence[Callable[[], Awaitable[_T]]]) -> list[_T]:
        """Run independent steps, at most ``max_parallel`` at a time; one that raises ends the others."""
        gate = asyncio.Semaphore(self.max_parallel)

        async def one(job: Callable[[], Awaitable[_T]]) -> _T:
            async with gate:
                return await job()

        tasks = [asyncio.create_task(one(job)) for job in jobs]
        try:
            return await asyncio.gather(*tasks)
        except BaseException:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            raise

    def _evidence(self, label: str) -> evidence.RolloutEvidence:
        rollout = self.rollouts[label]
        return evidence.RolloutEvidence(view=rollout.view, trajectory=trajectory.render(rollout.messages), user_data_dir=rollout.user_data_dir)

    def _decisions(self) -> dict[str, str]:
        return {label: stage.decision for label, stage in self.stages.items()}

    async def _ask(self, session: Awaitable[SessionReply]) -> SessionReply:
        """A session that could not run gave no answer; the step has a rule for that, so nothing is raised."""
        try:
            return await session
        except Exception as exc:
            return SessionReply(text="", context_dir=self.work_dir / "missing", ok=False, error=f"{type(exc).__name__}: {exc}"[:600])

    # -- steps -------------------------------------------------------------------

    async def _roll(self, label: str, tree: surface.Tree) -> None:
        """Run the request once under a harness. A dead rollout is recorded, never raised."""
        self._check_budget(f"rollout {label}")
        started = time.monotonic()
        try:
            rollout = await self.driver.rollout(label, tree, self.task)
        except Exception as exc:
            rollout = Rollout(view=selection.RunView(label=label, error=f"{type(exc).__name__}: {exc}"[:600]), user_data_dir=self.work_dir / "missing")
        rollout.view.label = label
        rollout.view.seconds = round(time.monotonic() - started, 3)
        self.rollouts[label] = rollout
        self.ledger.rollout(label, rollout.view.seconds)
        await self._progress(f"rolled {label}")

    async def _roll_all(self, trees: Mapping[str, surface.Tree]) -> None:
        await self._phase([lambda label=label, tree=tree: self._roll(label, tree) for label, tree in trees.items()])

    async def _stage(self, label: str, dim: str, job: str, *, current: surface.Tree, pool: Sequence[str] = (), decisions: Mapping[str, str] | None = None) -> Stage:
        """Let a session edit ``current``; an invalid proposal is retried once, then ``current`` stays."""
        self._check_budget(f"session {label}")
        stage = await self._edit(label, dim, job, current=current, pool=pool, decisions=decisions)
        self.stages[label] = stage
        self.ledger.session(label, stage.seconds, attempts=max(1, stage.attempts))
        await self._progress(f"{'composed' if dim in ('AGG', 'COMPOSE') else 'proposed'} {label}")
        return stage

    async def _edit(self, label: str, dim: str, job: str, *, current: surface.Tree, pool: Sequence[str], decisions: Mapping[str, str] | None) -> Stage:
        stage = Stage(label=label, dim=dim, tree=dict(current))
        root = self.work_dir / "context" / label
        try:
            layout = await asyncio.to_thread(
                evidence.build_context,
                root,
                task=self.task,
                seed_dir=self.seed_dir,
                harness=current,
                rollouts=[self._evidence(base) for base in self.base_labels],
                pool=[(name, self.stages[name].tree, self._evidence(name)) for name in pool],
                decisions=decisions,
                library=self.library,
            )
        except Exception as exc:
            stage.fell_back, stage.error = True, f"could not build the evidence: {type(exc).__name__}: {exc}"
            return stage
        message, handle, err = prompts.mission(job, layout), None, ""
        for _ in range(STAGE_ATTEMPTS):
            if handle is None:
                reply = await self._ask(self.driver.session(label, message, root))
            else:
                reply = await self._ask(self.driver.follow_up(handle, f"# YOUR PREVIOUS ATTEMPT WAS REJECTED\n\n{err}\n\nFix it in `context/harness/` and reply again."))
            handle = reply.handle
            stage.attempts += 1
            stage.seconds += reply.seconds
            stage.thread_id = reply.thread_id or stage.thread_id
            if not reply.ok:
                err = reply.error or "the session did not finish"
                break
            tree, err = await asyncio.to_thread(self._accept, reply.context_dir / "harness", current)
            if not err:
                stage.tree = tree
                stage.kept_base = surface.is_unchanged(current, tree)
                stage.notes = selection.parse_notes(reply.text)
                return stage
        stage.fell_back, stage.error = True, err
        return stage

    @staticmethod
    def _accept(harness_dir: Path, current: surface.Tree) -> tuple[surface.Tree, str]:
        """Read a proposal back; the text is the reason to reject it, or empty."""
        rejected: list[str] = []
        tree = surface.read_tree(harness_dir, rejected=rejected)
        if rejected:
            return tree, (
                "these files are off the editable surface and were not applied: " + ", ".join(sorted(rejected)[:6]) + ". Only guidance.md, memory.md and skills/<name>/SKILL.md are editable; names use lowercase letters, digits, `_` or `-`."
            )
        if not surface.is_unchanged({}, current) and not any((harness_dir / name).is_file() for name in surface.ALWAYS_ON):
            return tree, "`context/harness/` came back without guidance.md and memory.md -- empty a file to remove its text, do not delete it"
        surface.autotrigger(tree)
        try:
            surface.validate(tree)
        except ValueError as exc:
            return tree, str(exc)
        return tree, ""

    async def _parallel(self) -> list[str]:
        """WIDTH: 2k independent candidates from shared evidence, then k independent compositions."""
        specs = [(f"{dim.lower()}{i}", dim, i) for i in range(1, self.k + 1) for dim in ("INV", "DOM")]
        await self._phase([lambda label=label, dim=dim, i=i: self._stage(label, dim, prompts.propose(self.task, dim, k=self.k, index=i), current=self.base_tree) for label, dim, i in specs])
        candidates = [label for label, _, _ in specs]
        await self._roll_all({label: self.stages[label].tree for label in candidates})
        # Taken once per phase, so no session of the phase reads another's notes.
        decisions = self._decisions()
        finals = [f"agg{i}" for i in range(1, self.k + 1)]
        await self._phase([lambda label=label, i=i: self._stage(label, "AGG", prompts.aggregate(self.task, k=self.k, index=i), current=self.base_tree, pool=candidates, decisions=decisions) for i, label in enumerate(finals, 1)])
        await self._roll_all({label: self.stages[label].tree for label in finals})
        return finals

    async def _sequential(self) -> list[str]:
        """DEPTH: k nested rounds over the same base evidence."""
        current = self.base_tree
        history: list[str] = []
        for t in range(1, self.k + 1):
            decisions, seen, round_t = self._decisions(), tuple(history), t if self.k > 1 else None
            specs = [(f"inv{t}", "INV"), (f"dom{t}", "DOM")]
            await self._phase(
                [
                    lambda label=label, dim=dim, t=t, current=current, seen=seen, decisions=decisions, round_t=round_t: self._stage(
                        label, dim, prompts.propose(self.task, dim, k=self.k, index=t, round_t=round_t), current=current, pool=seen, decisions=decisions
                    )
                    for label, dim in specs
                ]
            )
            await self._roll_all({label: self.stages[label].tree for label, _ in specs})
            history += [label for label, _ in specs]
            job = prompts.aggregate(self.task) if self.k == 1 else prompts.compose_round(self.task, t=t, k=self.k)
            stage = await self._stage(f"c{t}", "COMPOSE", job, current=current, pool=tuple(history), decisions=self._decisions())
            await self._roll(f"c{t}", stage.tree)
            history.append(f"c{t}")
            current = stage.tree
        return [f"c{t}" for t in range(1, self.k + 1)]

    async def _select(self, finals: Sequence[str]) -> dict[str, Any]:
        """Pick the final that is delivered. The base run is not in the pool and cost plays no part."""
        pool = [label for label in finals if self.rollouts[label].view.delivered]
        record: dict[str, Any] = {"pool": pool, "dropped": [label for label in finals if label not in pool]}
        if not pool:
            return {**record, "chosen": None, "method": "none", "why": "No composed harness left a result."}
        if len(finals) == 1:
            return {**record, "chosen": pool[0], "method": "trivial", "why": "The only final; delivered without a selector session."}
        self._check_budget("selection")
        id_map = selection.assign_ids(pool, seed_text=f"{self.task}|{self.k}|{self.mode}")
        root = self.work_dir / "context" / "select"
        ids = ", ".join(sorted(id_map))
        message = (
            f"{prompts.select(self.task, len(id_map))}\n\n# YOUR EVIDENCE\n\nIt is on disk, in `{prompts.CONTEXT_DIR}/`. Read it -- do not answer from this message alone. Open every candidate before choosing. Choose exactly one of: {ids}."
        )

        async def session() -> SessionReply:
            candidates = {anon: self._evidence(label) for anon, label in id_map.items()}
            await asyncio.to_thread(evidence.build_selection_context, root, task=self.task, seed_dir=self.seed_dir, candidates=candidates)
            return await self.driver.session("select", message, root)

        reply = await self._ask(session())
        self.ledger.extra("select", reply.seconds)
        record.update(id_map=id_map, thread_id=reply.thread_id)
        chosen, why = selection.parse_choice(reply.text, id_map) if reply.ok else (None, "")
        if chosen in pool:
            return {**record, "chosen": chosen, "method": "selector", "why": why}
        return {**record, "chosen": pool[0], "method": "fallback", "why": f"The selector gave no usable choice ({reply.error or 'no choice block'}); the first final stands in."}

    async def _reflect(self, chosen: Mapping[str, Any]) -> dict[str, Any]:
        """What each edit did, from every candidate, and at most one lesson for later requests."""
        nothing = {"experience": {}, "edits": "", "thread_id": ""}
        if chosen["method"] == "fallback":
            return {**nothing, "error": "No session picked this harness over the others, so nothing was learned from it."}
        try:
            self._check_budget("reflection")
            reply = await self._reflection_session(chosen)
        except Exception as exc:
            # The result is already chosen; it does not depend on the reflection.
            return {**nothing, "error": str(exc)[:600]}
        self.ledger.extra("experience", reply.seconds)
        if not reply.ok:
            return {**nothing, "thread_id": reply.thread_id, "error": reply.error}
        return {"experience": selection.parse_experience(reply.text), "edits": selection.edits_record(reply.text), "thread_id": reply.thread_id, "error": ""}

    async def _reflection_session(self, chosen: Mapping[str, Any]) -> SessionReply:
        root = self.work_dir / "context" / "experience"
        label = chosen["chosen"]
        layout = await asyncio.to_thread(
            evidence.build_context,
            root,
            task=self.task,
            seed_dir=self.seed_dir,
            harness=self.stages[label].tree,
            rollouts=[self._evidence(base) for base in self.base_labels],
            pool=[(name, self.stages[name].tree, self._evidence(name)) for name in self.stages],
            decisions=self._decisions(),
            base_harness=self.base_tree,
            adoption={"chosen_label": label, "candidate_ids": chosen.get("id_map") or {}, "reason": chosen["why"]},
        )
        message = "\n\n".join(
            [
                prompts.experience(self.task),
                f"# WHAT HAPPENED\n\nHarness {label} was adopted. The selection reasoning was:\n\n{chosen['why']}\n\n"
                "context/adoption.json maps any anonymous IDs in that reasoning to rollout labels. Compare context/harness/ with context/base_harness/ and the candidates in context/pool/. "
                "Read the decisions and execution contrasts before writing. Do not change any file.",
                prompts.mission("", layout),
            ]
        )
        return await self.driver.session("experience", message, root)

    async def run(self) -> dict[str, Any]:
        """Run every step. ``chosen`` in the returned record names the final to deliver, or is None."""
        self.result.update(chosen=None, outcome="running")
        try:
            await self._roll_all({label: self.base_tree for label in self.base_labels})
            if not any(self.rollouts[label].worked for label in self.base_labels):
                raise NoBaseRunError(next((r.view.error for r in self.rollouts.values() if r.view.error), "") or "no run of the unmodified agent did any work")
            finals = await (self._sequential() if self.mode == "sequential" else self._parallel())
            self.ledger.assert_identity()
            chosen = await self._select(finals)
            self.result.update(selection=chosen, chosen=chosen["chosen"])
            if chosen["chosen"] is None:
                self.result.update(outcome="no_result", error=chosen["why"])
            else:
                tree = self.stages[chosen["chosen"]].tree
                self.result.update(outcome="completed", chosen_harness=tree, harness_changed=not surface.is_unchanged(self.base_tree, tree))
                # The result is ready; a reader can already look at it.
                await self._progress("chosen")
                self.result["reflection"] = await self._reflect(chosen)
        except BudgetExhaustedError as exc:
            self.result.update(outcome="budget_exhausted", error=str(exc))
        except NoBaseRunError as exc:
            self.result.update(outcome="base_failed", error=str(exc))
        await self._progress("finished")
        return dict(self.result)
