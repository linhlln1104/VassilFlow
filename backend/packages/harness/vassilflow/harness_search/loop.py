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
# Modified for VassilFlow from harness2/core/recursion.py (run_parallel and
# _run_stage) and harness2/core/selection.py (selection and reflection): the
# stages run one after another on one GPU, rollouts and sessions are VassilFlow
# runs behind a driver, the base rollout stays in the selection pool, the
# host's verification ranks the pool, and an adapted harness must confirm its
# result on fresh rollouts before it is adopted.

"""One harness-search experiment: Propose, Probe, Compose, Evaluate.

1. Roll the base harness ``k`` times on fresh copies of the frozen task files.
2. Propose: ``k`` INV and ``k`` DOM sessions each edit a copy of the base
   harness from the base evidence; an invalid proposal gets one retry, then
   inherits the base harness.
3. Probe: roll each candidate once.
4. Compose: ``k`` aggregation sessions read every candidate and its rollout and
   compose one final harness each; roll each final once.
5. Evaluate: rank every rollout by the host's own verification and nominate the
   cheapest adapted harness of the best tier. Then roll the base and the
   nominee ``confirm_rollouts`` times each, on the confirmation requests when
   the caller gave some. The nominee is adopted when its results are no worse
   and it is better or clearly cheaper; otherwise the base stays.
   With ``confirm_rollouts=0`` the finals compete on their one rollout: a single
   winner is chosen outright, and a tie goes to an anonymous selector session
   that may pick the base. A failure of the selector keeps the base.
6. If a non-base harness was chosen, a reflection session writes the edit
   record and at most one transferable lesson for a person to review.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from vassilflow.harness_search import evidence, prompts, selection, surface, trajectory
from vassilflow.harness_search.ledger import Ledger

STAGE_ATTEMPTS = 2


class BudgetExhaustedError(RuntimeError):
    """The experiment's wall-time budget ran out before a step started."""


@dataclass
class Rollout:
    view: selection.RunView
    user_data_dir: Path
    messages: list[dict[str, Any]] = field(default_factory=list)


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
    """How the loop reaches real runs. The Gateway implements it with AgentRuns."""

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
    # Files this harness names although only a rollout created them.
    names_rollout_files: list[str] = field(default_factory=list)

    def to_dict(self, base_tree: surface.Tree) -> dict[str, Any]:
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
            "names_rollout_files": self.names_rollout_files,
            "diff": surface.diff_summary(base_tree, self.tree),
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
        base_tree: surface.Tree,
        seed_dir: Path,
        library: Sequence[Mapping[str, Any]] = (),
        task_prompts: prompts.TaskPrompts | None = None,
        deadline: float | None = None,
        confirm_rollouts: int = 0,
        confirm_tasks: Sequence[str] = (),
        on_progress: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> None:
        surface.validate(base_tree)
        self.driver = driver
        self.work_dir = work_dir
        self.task = task
        self.k = int(k)
        self.base_tree = dict(base_tree)
        self.seed_dir = seed_dir
        self.library = list(library)
        self.tp = task_prompts or prompts.TaskPrompts(work=task)
        self.deadline = deadline
        self.confirm_rollouts = int(confirm_rollouts)
        self.confirm_tasks = list(confirm_tasks)
        self.on_progress = on_progress
        self.ledger = Ledger(k=self.k)
        self.rollouts: dict[str, Rollout] = {}
        self.stages: dict[str, Stage] = {}
        self.result: dict[str, Any] = {"k": self.k, "step": "queued"}

    # -- bookkeeping -------------------------------------------------------------

    def _check_budget(self, step: str) -> None:
        if self.deadline is not None and time.monotonic() >= self.deadline:
            raise BudgetExhaustedError(f"the experiment's time budget ran out before {step}")

    async def _progress(self, step: str) -> None:
        self.result["step"] = step
        self.result["rollouts"] = {label: r.view.to_dict() for label, r in self.rollouts.items()}
        self.result["stages"] = {label: stage.to_dict(self.base_tree) for label, stage in self.stages.items()}
        self.result["ledger"] = self.ledger.to_dict()
        if self.on_progress is not None:
            await self.on_progress(dict(self.result))

    def _evidence(self, label: str, *, with_harness: bool = False) -> evidence.RolloutEvidence:
        rollout = self.rollouts[label]
        stage = self.stages.get(label)
        return evidence.RolloutEvidence(
            view=rollout.view,
            trajectory=trajectory.render(rollout.messages),
            changes=evidence.changes_markdown(rollout.view, self.seed_dir, rollout.user_data_dir),
            harness=(stage.tree if stage else self.base_tree) if with_harness else None,
            notes=(stage.notes or stage.error) if stage else "",
        )

    # -- steps -------------------------------------------------------------------

    async def _roll(self, label: str, tree: surface.Tree, *, confirm_task: str | None = None) -> None:
        self._check_budget(f"rollout {label}")
        started = time.monotonic()
        rollout = await self.driver.rollout(label, tree, confirm_task or self.task)
        rollout.view.label = label
        rollout.view.seconds = round(time.monotonic() - started, 3)
        self.rollouts[label] = rollout
        (self.ledger.rollout if confirm_task is None else self.ledger.extra)(label, rollout.view.seconds)
        await self._progress(f"rolled {label}")

    def _rollout_files(self, tree: surface.Tree, labels: Sequence[str]) -> list[str]:
        """Files the tree names that no later task starts with: only these rollouts created them."""
        existing = [path.relative_to(self.seed_dir).as_posix() for path in evidence.iter_files(self.seed_dir)]
        created = {rel for label in labels for rel in self.rollouts[label].view.changed} - set(existing)
        inherited = set(surface.files_named(self.base_tree, created, existing))
        return [rel for rel in surface.files_named(tree, created, existing) if rel not in inherited]

    async def _run_stage(self, label: str, dim: str, job: str, *, pool: Sequence[str] = ()) -> Stage:
        """Build evidence, let a session edit the harness, retry an invalid proposal once."""
        self._check_budget(f"session {label}")
        base_labels = [f"base{i}" for i in range(1, self.k + 1)]
        root = self.work_dir / "context" / label
        layout = evidence.build_context(
            root,
            task=self.task,
            harness=self.base_tree,
            base=[self._evidence(lbl) for lbl in base_labels],
            base_harness=self.base_tree if pool else None,
            pool=[self._evidence(lbl, with_harness=True) for lbl in pool],
            library=self.library,
        )
        message = prompts.mission(job, layout)
        err = ""
        stage = Stage(label=label, dim=dim, tree=dict(self.base_tree))
        handle = None
        for attempt in range(1, STAGE_ATTEMPTS + 1):
            if handle is None:
                reply = await self.driver.session(label, message, root)
            else:
                reply = await self.driver.follow_up(handle, f"# YOUR PREVIOUS ATTEMPT WAS REJECTED\n\n{err}\n\nFix it in `context/harness/` and reply again.")
            handle = reply.handle
            stage.attempts += 1
            stage.seconds += reply.seconds
            stage.thread_id = reply.thread_id or stage.thread_id
            if not reply.ok:
                err = reply.error or "the session did not finish"
                break
            rejected: list[str] = []
            new = surface.read_tree(reply.context_dir / "harness", rejected=rejected)
            if rejected:
                err = (
                    "these files are off the editable surface and were not applied: "
                    + ", ".join(sorted(rejected)[:6])
                    + ". Only guidance.md, memory.md and skills/<name>/SKILL.md are editable; names use lowercase letters, digits, `_` or `-`."
                )
                continue
            if not surface.always_on_text(new) and surface.always_on_text(self.base_tree) and not surface.skill_names(new):
                err = "`context/harness/` came back empty -- edit the files, do not delete them all"
                continue
            surface.autotrigger(new)
            try:
                surface.validate(new)
            except ValueError as exc:
                err = str(exc)
                continue
            kept_base = surface.is_unchanged(self.base_tree, new)
            if not kept_base and not surface.scope_text(new):
                err = f"`context/harness/{surface.SCOPE}` is missing: write one or two sentences that name the kind of request this harness is for"
                continue
            named = self._rollout_files(new, [*base_labels, *pool])
            stage.tree = new
            stage.kept_base = kept_base
            stage.notes = selection.parse_notes(reply.text)
            stage.names_rollout_files = named
            if not named or attempt == STAGE_ATTEMPTS:
                return stage
            err = (
                "the harness names files that only a rollout of this one task created: "
                + ", ".join(named[:12])
                + ". A later task does not start with them and may not want them. Remove every list of files or parts to deliver; keep only facts about files that existed before the rollouts, and checks for whatever the request asks for."
            )
        if stage.tree != self.base_tree:
            # The first answer was valid; only the retry for its file names failed.
            return stage
        stage.tree = dict(self.base_tree)
        stage.fell_back = True
        stage.error = err
        return stage

    async def _select(self) -> dict[str, Any]:
        labels = [f"base{i}" for i in range(1, self.k + 1)] + [f"agg{i}" for i in range(1, self.k + 1)]
        views = [self.rollouts[label].view for label in labels if label in self.rollouts]
        tier = selection.top_tier(views)
        tier_labels = [view.label for view in tier]
        record: dict[str, Any] = {"pool": labels, "tier": tier_labels, "keys": {view.label: list(selection.objective_key(view)) for view in views}}
        base_in_tier = [label for label in tier_labels if label.startswith("base")]
        if len(tier) == 1:
            record.update(chosen=tier_labels[0], method="host_evidence", why="Only this rollout reached the best host verification.")
            return record
        self._check_budget("selection")
        id_map = selection.assign_ids(tier_labels, seed_text=f"{self.task}|{self.k}")
        root = self.work_dir / "context" / "select"
        evidence.build_selection_context(root, task=self.task, seed_dir=self.seed_dir, candidates={anon: (self.rollouts[label].view, self.rollouts[label].user_data_dir) for anon, label in id_map.items()})
        reply = await self.driver.session("select", prompts.select(self.tp, len(id_map)) + f"\n\nThe material is in `{prompts.CONTEXT_DIR}/`.", root)
        self.ledger.extra("select", reply.seconds)
        chosen, why = selection.parse_choice(reply.text, id_map) if reply.ok else (None, "")
        record["id_map"] = id_map
        record["thread_id"] = reply.thread_id
        if chosen in tier_labels:
            record.update(chosen=chosen, method="selector", why=why)
        else:
            fallback = base_in_tier[0] if base_in_tier else sorted(tier_labels)[0]
            record.update(chosen=fallback, method="fallback", why=f"The selector gave no usable choice ({reply.error or 'no choice block'}); kept {fallback}.")
        return record

    async def _confirm(self) -> dict[str, Any]:
        """Nominate one adapted harness, then judge it on rollouts it was not picked for."""
        views = [rollout.view for rollout in self.rollouts.values()]
        tier = selection.top_tier(views)
        record: dict[str, Any] = {"pool": [view.label for view in views], "tier": [view.label for view in tier], "keys": {view.label: list(selection.objective_key(view)) for view in views}}
        adapted = [view for view in tier if view.label in self.stages and not surface.is_unchanged(self.base_tree, self.stages[view.label].tree)]
        if not adapted:
            record.update(chosen="base1", method="host_evidence", why="No adapted harness reached the best host verification.")
            return record
        nominee = selection.nominate(adapted)
        tasks = self.confirm_tasks or [self.task]
        pairs: list[tuple[str, selection.RunView, selection.RunView]] = []
        for i in range(self.confirm_rollouts):
            task = tasks[i % len(tasks)]
            labels = (f"confirm{i + 1}-base", f"confirm{i + 1}-{nominee}")
            await self._roll(labels[0], self.base_tree, confirm_task=task)
            await self._roll(labels[1], self.stages[nominee].tree, confirm_task=task)
            pairs.append((task, self.rollouts[labels[0]].view, self.rollouts[labels[1]].view))
        verdict = {"nominee": nominee, "other_requests": bool(self.confirm_tasks), **selection.confirm(pairs)}
        record.update(chosen=nominee if verdict["confirmed"] else "base1", method="confirmation", why=verdict["why"], confirmation=verdict)
        return record

    async def _reflect(self, chosen: str, why: str) -> dict[str, Any]:
        self._check_budget("reflection")
        candidates = [label for label in self.stages if label in self.rollouts]
        root = self.work_dir / "context" / "experience"
        layout = evidence.build_context(
            root,
            task=self.task,
            harness=self.stages[chosen].tree,
            base=[self._evidence(f"base{i}") for i in range(1, self.k + 1)],
            base_harness=self.base_tree,
            pool=[self._evidence(label, with_harness=True) for label in candidates],
            library=self.library,
        )
        message = "\n\n".join(
            [
                prompts.experience(self.tp),
                f"# WHAT HAPPENED\n\nHarness {chosen} was adopted. The selection reasoning was:\n\n{why}\n\nCompare context/harness/ (the adopted one) with context/base_harness/ and the candidates in context/pool/. Do not edit any file.",
                prompts.mission("", layout),
            ]
        )
        reply = await self.driver.session("experience", message, root)
        self.ledger.extra("experience", reply.seconds)
        return {"experience": selection.parse_experience(reply.text) if reply.ok else {}, "edits": selection.edits_record(reply.text) if reply.ok else "", "thread_id": reply.thread_id, "error": reply.error}

    async def run(self) -> dict[str, Any]:
        """Run every step; the returned record always names a chosen harness."""
        try:
            for i in range(1, self.k + 1):
                await self._roll(f"base{i}", self.base_tree)
            for i in range(1, self.k + 1):
                for dim in ("INV", "DOM"):
                    label = f"{dim.lower()}{i}"
                    self.stages[label] = await self._run_stage(label, dim, prompts.propose(self.tp, dim, k=self.k, index=i))
                    self.ledger.session(label, self.stages[label].seconds, attempts=max(1, self.stages[label].attempts))
                    await self._progress(f"proposed {label}")
            for label in [f"{d}{i}" for i in range(1, self.k + 1) for d in ("inv", "dom")]:
                await self._roll(label, self.stages[label].tree)
            candidates = [f"{d}{i}" for i in range(1, self.k + 1) for d in ("inv", "dom")]
            for i in range(1, self.k + 1):
                label = f"agg{i}"
                self.stages[label] = await self._run_stage(label, "AGG", prompts.aggregate(self.tp, k=self.k, index=i), pool=candidates)
                self.ledger.session(label, self.stages[label].seconds, attempts=max(1, self.stages[label].attempts))
                await self._progress(f"composed {label}")
            for i in range(1, self.k + 1):
                await self._roll(f"agg{i}", self.stages[f"agg{i}"].tree)
            self.ledger.assert_identity()
            self.result["diversity"] = surface.diversity({label: stage.tree for label, stage in self.stages.items() if label.startswith("agg")})
            chosen = await (self._confirm() if self.confirm_rollouts else self._select())
            self.result["selection"] = chosen
            label = chosen["chosen"]
            self.result["chosen"] = label
            harness = self.base_tree if label.startswith("base") else self.stages[label].tree
            # A final that kept the base harness won by rollout noise, not by an edit.
            is_base = label.startswith("base") or surface.is_unchanged(self.base_tree, harness)
            self.result["chosen_is_base"] = is_base
            self.result["chosen_harness"] = harness
            if not is_base:
                self.result["reflection"] = await self._reflect(label, chosen.get("why", ""))
            self.result["outcome"] = "completed"
        except BudgetExhaustedError as exc:
            self.result.update(outcome="budget_exhausted", error=str(exc), chosen="base1", chosen_is_base=True, chosen_harness=self.base_tree)
        await self._progress("finished")
        return dict(self.result)
