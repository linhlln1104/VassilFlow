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
# in its own session, one width bounds every concurrent phase, the host checks
# each result before it can be chosen, and the ``optimized`` profile, the
# ``focused`` mode and the early stops are additions.

"""Improve one request: Propose, Probe and Compose around its own runs.

1. Roll the unmodified harness ``k`` times on fresh copies of the frozen files.
2. Parallel recursion: ``k`` INV and ``k`` DOM sessions each edit the harness
   from the base evidence, each candidate is rolled once, and ``k`` sessions
   each compose one final harness from all of them, which is rolled once.
   Sequential recursion: ``k`` rounds of one INV, one DOM and one composition,
   each round editing the harness the round before composed.
3. The host checks every result (``product.py``); only a valid one is offered.
   In the ``reference`` profile the finals are the candidates: with ``k = 1``
   there is one, and it is the answer by rule; otherwise a session that sees
   only what they produced, under anonymous ids, picks one. The ``optimized``
   profile lets every valid result take part, those of the unmodified agent too.
   Cost takes part in neither.
4. A reflection session records what each edit did and at most one lesson for
   later requests of the project.

``focused`` (optimized only) spends the runs differently: ``k + 1`` base runs,
the differences between their results worked out by the host, then ``k`` rounds of
one merged editing session and one run.

An invalid proposal gets one retry and then inherits the harness it edited, so
every step always has a harness to run. A selector that gives no usable choice
ends the experiment as ``selection_failed``: no result stands in for its answer.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence, Set
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any, Literal, Protocol, TypeVar

from vassilflow.harness_search import component_use, costs, evidence, product, prompts, selection, surface, task_types, trajectory
from vassilflow.harness_search.ledger import Ledger

STAGE_ATTEMPTS = 2
SELECT_ATTEMPTS = 2
Mode = Literal["parallel", "sequential", "focused"]
Profile = Literal["reference", "optimized"]
_T = TypeVar("_T")


@dataclass(frozen=True)
class Plan:
    """What one experiment does beyond the reference method. The defaults are the reference."""

    profile: Profile = "reference"
    # ``google`` keeps the original sentence on frequency at k = 1, for a comparison of the two texts.
    wording: prompts.Wording = "evidence"
    # ``all`` lets every valid result take part in the choice; ``finals`` only the composed ones.
    select_from: Literal["finals", "all"] = "finals"
    # General craft of the kind of work, in the editing sessions.
    task_lens: bool = False
    # An unchanged harness is a new draw of the same agent. Leaving it out saves a run and loses a sample.
    reuse_unchanged: bool = False
    # Take a base result as soon as the host's own checks confirmed one.
    stop_when_verified: bool = False
    # Take the base result when every base run left the same one.
    stop_when_identical: bool = False
    # The lesson serves later requests only; a one-off request does not need it.
    reflect: bool = True
    # Kinds of parts beyond instructions that the operator allows; see ``surface.COMPONENTS``.
    components: frozenset[str] = surface.NO_COMPONENTS

    @classmethod
    def of(cls, profile: Profile, **changes: Any) -> Plan:
        """The plan of a profile. What was not measured yet stays off in both."""
        own = {"select_from": "all", "task_lens": True} if profile == "optimized" else {}
        return cls(profile=profile, **{**own, **changes})

    def to_dict(self) -> dict[str, Any]:
        return asdict(self) | {"components": sorted(self.components), "prompts": prompts.version(self.wording)}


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
        plan: Plan | None = None,
        required: Sequence[str] = (),
        library: Sequence[Mapping[str, Any]] = (),
        max_parallel: int = 1,
        deadline: float | None = None,
        on_progress: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
        spent: Callable[[], Sequence[costs.RunCost]] | None = None,
        cap_reached: Callable[[], str | None] | None = None,
    ) -> None:
        plan = plan or Plan()
        if mode == "focused" and plan.profile != "optimized":
            raise ValueError("The focused mode belongs to the optimized profile; the reference method has no such mode")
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
        self.plan = plan
        self.spent = spent
        self.cap_reached = cap_reached
        self.contract = product.read_request(task, seed_dir, required=required)
        self.lens = ""
        if plan.task_lens:
            self.lens = task_types.lens(task_types.task_type(task, [path.name for section in evidence.SEED_SECTIONS for path in evidence.iter_files(seed_dir / section)]))
        # Every request starts from the unmodified agent. What earlier requests
        # taught reaches this one only as reading material for the proposers.
        self.base_tree: surface.Tree = {}
        self.base_labels = [f"base{i}" for i in range(1, self.k + (2 if mode == "focused" else 1))]
        self.ledger = Ledger(k=self.k, focused=mode == "focused")
        self.rollouts: dict[str, Rollout] = {}
        self.stages: dict[str, Stage] = {}
        self.result: dict[str, Any] = {"k": self.k, "mode": mode, "step": "queued", "plan": plan.to_dict()}
        self._saving = asyncio.Lock()

    # -- bookkeeping -------------------------------------------------------------

    def _check_budget(self, step: str) -> None:
        if self.deadline is not None and time.monotonic() >= self.deadline:
            raise BudgetExhaustedError(f"the experiment's time budget ran out before {step}")
        if self.cap_reached is not None and (cap := self.cap_reached()):
            raise BudgetExhaustedError(f"the experiment reached its cap ({cap}) before {step}")

    async def _progress(self, step: str) -> None:
        async with self._saving:
            self.result["step"] = step
            self.result["rollouts"] = {label: r.view.to_dict() for label, r in self.rollouts.items()}
            self.result["stages"] = {label: stage.to_dict() for label, stage in self.stages.items()}
            self.result["ledger"] = self.ledger.to_dict()
            self.result["contract"] = self.contract.to_dict()
            # Whatever the ending, the owner can still open and take one of these.
            self.result["candidates"] = self._valid(self.rollouts)
            if self.spent is not None:
                self.result["cost"] = costs.summary(self.spent())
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

    def _valid(self, labels: Iterable[str]) -> list[str]:
        """Those with a result of their own that the host may offer."""
        return sorted(label for label in labels if self.rollouts[label].view.valid and not self.rollouts[label].view.reused)

    def _assess(self, label: str) -> None:
        rollout = self.rollouts[label]
        product.assess(rollout.view, rollout.user_data_dir, self.seed_dir, self.contract)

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
        if self.plan.reuse_unchanged and label not in self.base_labels and (same := self._same_harness(tree)):
            source = self.rollouts[same]
            self.rollouts[label] = replace(source, view=replace(source.view, label=label, reused=same, seconds=0.0, tokens=0))
            self.ledger.reused(label)
            return await self._progress(f"reused {same} for {label}")
        self._check_budget(f"rollout {label}")
        started = time.monotonic()
        try:
            rollout = await self.driver.rollout(label, tree, self.task)
        except Exception as exc:
            rollout = Rollout(view=selection.RunView(label=label, error=f"{type(exc).__name__}: {exc}"[:600]), user_data_dir=self.work_dir / "missing")
        rollout.view.label = label
        rollout.view.seconds = round(time.monotonic() - started, 3)
        rollout.view.components = component_use.track(tree, rollout.messages)
        self.rollouts[label] = rollout
        await asyncio.to_thread(self._assess, label)
        self.ledger.rollout(label, rollout.view.seconds)
        await self._progress(f"rolled {label}")

    def _same_harness(self, tree: surface.Tree) -> str | None:
        """A finished rollout of an equal harness."""
        trees = {**dict.fromkeys(self.base_labels, self.base_tree), **{label: stage.tree for label, stage in self.stages.items()}}
        return next((label for label, rollout in self.rollouts.items() if rollout.worked and not rollout.view.reused and surface.is_unchanged(trees[label], tree)), None)

    async def _roll_bases(self) -> None:
        await self._roll_all({label: self.base_tree for label in self.base_labels})
        if not any(self.rollouts[label].worked for label in self.base_labels):
            raise NoBaseRunError(next((r.view.error for r in self.rollouts.values() if r.view.error), "") or "no run of the unmodified agent did any work")
        learned = product.learn_from_runs(self.contract, [self.rollouts[label].view for label in self.base_labels], self.seed_dir)
        if learned != self.contract:
            self.contract = learned
            for label in self.base_labels:
                await asyncio.to_thread(self._assess, label)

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
                differences=self.mode == "focused",
            )
        except Exception as exc:
            stage.fell_back, stage.error = True, f"could not build the evidence: {type(exc).__name__}: {exc}"
            return stage
        message, handle, err = prompts.mission(job, layout), None, ""
        for _ in range(STAGE_ATTEMPTS):
            if handle is None:
                reply = await self._ask(self.driver.session(label, message, root))
            else:
                reply = await self._ask(self.driver.follow_up(handle, f"{prompts.REJECTED}\n\n{err}\n\nFix it in `context/harness/` and reply again."))
            handle = reply.handle
            stage.attempts += 1
            stage.seconds += reply.seconds
            stage.thread_id = reply.thread_id or stage.thread_id
            if not reply.ok:
                err = reply.error or "the session did not finish"
                break
            tree, err = await asyncio.to_thread(self._accept, reply.context_dir / "harness", current, self.plan.components)
            if not err:
                stage.tree = tree
                stage.kept_base = surface.is_unchanged(current, tree)
                stage.notes = selection.parse_notes(reply.text)
                return stage
        stage.fell_back, stage.error = True, err
        return stage

    @staticmethod
    def _accept(harness_dir: Path, current: surface.Tree, components: Set[str] = surface.NO_COMPONENTS) -> tuple[surface.Tree, str]:
        """Read a proposal back; the text is the reason to reject it, or empty."""
        rejected: list[str] = []
        tree = surface.read_tree(harness_dir, rejected=rejected, components=components)
        if rejected:
            return tree, ("these files are off the editable surface and were not applied: " + ", ".join(sorted(rejected)[:6]) + f". Only {prompts.editable(components)} are editable; names use lowercase letters, digits, `_` or `-`.")
        if not surface.is_unchanged({}, current) and not any((harness_dir / name).is_file() for name in surface.ALWAYS_ON):
            return tree, "`context/harness/` came back without guidance.md and memory.md -- empty a file to remove its text, do not delete it"
        surface.autotrigger(tree)
        try:
            surface.validate(tree, components)
        except ValueError as exc:
            return tree, str(exc)
        return tree, ""

    @property
    def _asked(self) -> dict[str, Any]:
        return {"wording": self.plan.wording, "components": self.plan.components, "lens": self.lens}

    async def _parallel(self) -> list[str]:
        """WIDTH: 2k independent candidates from shared evidence, then k independent compositions."""
        specs = [(f"{dim.lower()}{i}", dim, i) for i in range(1, self.k + 1) for dim in ("INV", "DOM")]
        await self._phase([lambda label=label, dim=dim, i=i: self._stage(label, dim, prompts.propose(self.task, dim, k=self.k, index=i, **self._asked), current=self.base_tree) for label, dim, i in specs])
        candidates = [label for label, _, _ in specs]
        await self._roll_all({label: self.stages[label].tree for label in candidates})
        # Taken once per phase, so no session of the phase reads another's notes.
        decisions = self._decisions()
        finals = [f"agg{i}" for i in range(1, self.k + 1)]
        jobs = {label: prompts.aggregate(self.task, k=self.k, index=i, **self._asked) for i, label in enumerate(finals, 1)}
        await self._phase([lambda label=label, job=job: self._stage(label, "AGG", job, current=self.base_tree, pool=candidates, decisions=decisions) for label, job in jobs.items()])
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
                        label, dim, prompts.propose(self.task, dim, k=self.k, index=t, round_t=round_t, **self._asked), current=current, pool=seen, decisions=decisions
                    )
                    for label, dim in specs
                ]
            )
            await self._roll_all({label: self.stages[label].tree for label, _ in specs})
            history += [label for label, _ in specs]
            job = prompts.aggregate(self.task, **self._asked) if self.k == 1 else prompts.compose_round(self.task, t=t, k=self.k, **self._asked)
            stage = await self._stage(f"c{t}", "COMPOSE", job, current=current, pool=tuple(history), decisions=self._decisions())
            await self._roll(f"c{t}", stage.tree)
            history.append(f"c{t}")
            current = stage.tree
        return [f"c{t}" for t in range(1, self.k + 1)]

    async def _focused(self) -> list[str]:
        """Settle what the base runs disagree on: one merged session and one run per round."""
        current = self.base_tree
        history: list[str] = []
        for t in range(1, self.k + 1):
            label = f"fix{t}"
            job = prompts.settle(self.task, t=t, k=self.k, bases=len(self.base_labels), **self._asked)
            stage = await self._stage(label, "COMPOSE", job, current=current, pool=tuple(history), decisions=self._decisions())
            await self._roll(label, stage.tree)
            history.append(label)
            current = stage.tree
        return history

    def _early(self) -> dict[str, Any] | None:
        """The base result that makes further runs unnecessary, when the plan allows one."""
        pool = self._valid(self.base_labels)
        record = {"pool": pool, "dropped": [], "problems": {}, "compared": False}
        verified = [label for label in pool if self.rollouts[label].view.verified]
        if self.plan.stop_when_verified and verified:
            return {**record, "chosen": verified[0], "method": "verified_base", "why": "The host's own checks passed on the final files of this run of the unmodified agent, so nothing was edited."}
        if self.plan.stop_when_identical and len(pool) == len(self.base_labels) > 1 and len(self._distinct(pool)) == 1:
            return {**record, "chosen": pool[0], "method": "identical", "why": f"All {len(pool)} runs of the unmodified agent left the same result, so nothing was edited."}
        return None

    def _distinct(self, labels: Iterable[str]) -> dict[str, str]:
        """One label for every different result, by its fingerprint; the unmodified agent's when it left the same."""
        first: dict[str, str] = {}
        for label in sorted(labels, key=lambda label: (label not in self.base_labels, label)):
            rollout = self.rollouts[label]
            first.setdefault(product.fingerprint(rollout.view, rollout.user_data_dir), label)
        return first

    async def _select(self, finals: Sequence[str]) -> dict[str, Any]:
        """Pick the result that is offered, among those that the host found valid. Cost plays no part.

        ``compared`` says whether a session really read more than one of them.
        """
        everyone = self.plan.select_from == "all"
        asked = [label for label in self.rollouts if everyone or label in finals]
        pool = self._valid(asked)
        dropped = [label for label in asked if label not in pool]
        problems = {label: self.rollouts[label].view.problems for label in dropped if self.rollouts[label].view.problems}
        record: dict[str, Any] = {"pool": pool, "dropped": dropped, "problems": problems, "compared": False}
        if not pool:
            reasons = "; ".join(f"{label}: {product.describe(self.rollouts[label].view.problems) or 'left nothing'}" for label in dropped)
            return {**record, "chosen": None, "method": "none", "why": f"No {'run' if everyone else 'composed harness'} left a valid result. {reasons}"}
        if not everyone and len(finals) == 1:
            return {**record, "chosen": pool[0], "method": "trivial", "why": "The only final. The method delivers it by rule; it was not compared with any other result."}
        if len(pool) == 1:
            return {**record, "chosen": pool[0], "method": "only_valid", "why": "The only valid result; the others were left out by the host's checks. It was not compared with any other result."}
        if everyone:
            pool = list((await asyncio.to_thread(self._distinct, pool)).values())
            if len(pool) == 1:
                return {**record, "chosen": pool[0], "method": "identical", "why": f"All {len(record['pool'])} valid results are the same."}
        return {**record, **await self._choose(pool)}

    async def _choose(self, pool: Sequence[str]) -> dict[str, Any]:
        """Let a session that sees only the results, under anonymous ids, pick one. Without its answer nothing is chosen."""
        self._check_budget("selection")
        id_map = selection.assign_ids(pool, seed_text=f"{self.task}|{self.k}|{self.mode}")
        everyone = self.plan.select_from == "all"
        root = self.work_dir / "context" / "select"
        ids = ", ".join(sorted(id_map))
        message = (
            f"{prompts.select(self.task, len(id_map), differences=everyone)}\n\n# YOUR EVIDENCE\n\nIt is on disk, in `{prompts.CONTEXT_DIR}/`. "
            f"Read it -- do not answer from this message alone. Open every candidate before choosing. Choose exactly one of: {ids}."
        )

        async def session() -> SessionReply:
            candidates = {anon: self._evidence(label) for anon, label in id_map.items()}
            await asyncio.to_thread(evidence.build_selection_context, root, task=self.task, seed_dir=self.seed_dir, candidates=candidates, differences=everyone)
            return await self.driver.session("select", message, root)

        record: dict[str, Any] = {"id_map": id_map, "thread_id": "", "attempts": 0}
        error, handle = "", None
        for _ in range(SELECT_ATTEMPTS):
            if handle is None:
                reply = await self._ask(session())
            else:
                reply = await self._ask(self.driver.follow_up(handle, f"{prompts.REJECTED}\n\n{error}\n\nReply again with the `<why>` block and the choice block. Choose exactly one of: {ids}."))
            record["attempts"] += 1
            record["thread_id"] = reply.thread_id or record["thread_id"]
            self.ledger.extra("select", reply.seconds)
            chosen, why = selection.parse_choice(reply.text, id_map) if reply.ok else (None, "")
            if chosen is not None:
                return {**record, "chosen": chosen, "method": "selector", "compared": True, "why": why}
            error = (reply.error or "the session did not finish") if not reply.ok else f"your reply had no choice block that names one of {ids}"
            # A session that died is started again; one that answered is asked again.
            handle = reply.handle if reply.ok else None
            self._check_budget("another selection attempt")
        return {**record, "chosen": None, "method": "failed", "why": f"The selector gave no usable choice in {SELECT_ATTEMPTS} attempts ({error}). No result was put forward; compare them and take one yourself."}

    async def _reflect(self, chosen: Mapping[str, Any]) -> dict[str, Any]:
        """What each edit did, from every candidate, and at most one lesson for later requests."""
        nothing = {"experience": {}, "edits": "", "thread_id": ""}
        if not self.plan.reflect:
            return {**nothing, "error": "", "skipped": "Reflection is off for this request."}
        if chosen["chosen"] not in self.stages:
            return {**nothing, "error": "", "skipped": "The result of the unmodified agent was taken, so no edited harness showed that it helps."}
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
            adoption={"chosen_label": label, "compared": chosen["compared"], "method": chosen["method"], "candidate_ids": chosen.get("id_map") or {}, "reason": chosen["why"]},
        )
        message = "\n\n".join(
            [
                prompts.experience(self.task),
                f"# WHAT HAPPENED\n\nHarness {label} was adopted. "
                + ("The selection reasoning was:" if chosen["compared"] else "NOTHING WAS COMPARED: its adoption says nothing about its quality. The record of the step says:")
                + f"\n\n{chosen['why']}\n\n"
                "context/adoption.json maps any anonymous IDs in that reasoning to rollout labels. Compare context/harness/ with context/base_harness/ and the candidates in context/pool/. "
                "Read the decisions and execution contrasts before writing. Do not change any file.",
                prompts.mission("", layout),
            ]
        )
        return await self.driver.session("experience", message, root)

    async def run(self) -> dict[str, Any]:
        """Run every step. ``chosen`` in the returned record names the result to offer, or is None."""
        self.result.update(chosen=None, outcome="running")
        try:
            await self._roll_bases()
            chosen = self._early()
            if chosen is None:
                finals = await {"parallel": self._parallel, "sequential": self._sequential, "focused": self._focused}[self.mode]()
                if self.mode != "focused" and not self.plan.reuse_unchanged:
                    self.ledger.assert_identity()
                chosen = await self._select(finals)
            self.result.update(selection=chosen, chosen=chosen["chosen"])
            if chosen["chosen"] is None:
                self.result.update(outcome="selection_failed" if chosen["method"] == "failed" else "no_result", error=chosen["why"])
            else:
                tree = self.stages[chosen["chosen"]].tree if chosen["chosen"] in self.stages else self.base_tree
                self.result.update(outcome="completed", chosen_harness=tree, harness_changed=not surface.is_unchanged(self.base_tree, tree))
                # The result is ready; a reader can already look at it.
                await self._progress("chosen")
                self.result["reflection"] = await self._reflect(chosen)
        except BudgetExhaustedError as exc:
            self.result.update(outcome="budget_exhausted", error=f"{exc}. Finished results can still be opened and taken.")
        except NoBaseRunError as exc:
            self.result.update(outcome="base_failed", error=str(exc))
        await self._progress("finished")
        return dict(self.result)
