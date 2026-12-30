"""Experiment records and the per-owner, per-project harness library.

Everything lives under the owner's user directory, so one user's experiments
and lessons are never visible to another. An adopted harness with a supported
lesson joins the library of its project, where only the editing sessions of
later experiments read it. No ordinary run ever receives a library entry.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import threading
import time
from collections.abc import Mapping, Sequence, Set
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from vassilflow.config.paths import Paths, get_paths
from vassilflow.harness_search import surface

_LOCK = threading.RLock()
NO_PROJECT = "_none"
EXPERIMENT_STATES = ("queued", "running", "succeeded", "failed", "cancelled", "interrupted")


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(8)}"


def _atomic_write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    # Windows refuses a replace while another reader holds the file open.
    for attempt in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 19:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(0.05)


def _read(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def setup_of(*, profile: str, mode: str, k: int, model: str | None, tag: str | None = None) -> dict[str, Any]:
    """What tells the libraries of two ways of running apart. ``tag`` names an arm or a repeat of a benchmark."""
    return {"profile": profile, "mode": mode, "k": k, "model": model, "tag": tag}


class HarnessSearchStore:
    """File store for one deployment; every method is scoped by ``user_id``."""

    def __init__(self, paths: Paths | None = None) -> None:
        self._paths = paths

    @property
    def paths(self) -> Paths:
        return self._paths or get_paths()

    def root(self, user_id: str) -> Path:
        return self.paths.user_dir(user_id) / "harness_search"

    def experiment_dir(self, user_id: str, experiment_id: str) -> Path:
        if not experiment_id.startswith("hx_") or not experiment_id[3:].isalnum():
            raise KeyError(experiment_id)
        return self.root(user_id) / "experiments" / experiment_id

    # Experiments -----------------------------------------------------------------

    def save_experiment(self, user_id: str, record: Mapping[str, Any]) -> None:
        with _LOCK:
            _atomic_write(self.experiment_dir(user_id, record["experiment_id"]) / "record.json", {**record, "updated_at": now()})

    def get_experiment(self, user_id: str, experiment_id: str) -> dict[str, Any] | None:
        try:
            path = self.experiment_dir(user_id, experiment_id) / "record.json"
        except KeyError:
            return None
        with _LOCK:
            return _read(path, None)

    def list_experiments(self, user_id: str) -> list[dict[str, Any]]:
        base = self.root(user_id) / "experiments"
        out = []
        with _LOCK:
            for path in sorted(base.glob("hx_*/record.json")) if base.is_dir() else []:
                record = _read(path, None)
                if isinstance(record, dict):
                    out.append(record)
        return sorted(out, key=lambda r: r.get("created_at", ""), reverse=True)

    def delete_experiment(self, user_id: str, experiment_id: str) -> None:
        """Remove an experiment's record with its copies and results. Its lesson stays in the library."""
        folder = self.experiment_dir(user_id, experiment_id)
        with _LOCK:
            # Without its record nothing lists it, even when a file below is held open for a moment.
            (folder / "record.json").unlink(missing_ok=True)
        shutil.rmtree(folder, ignore_errors=True)

    def interrupt_unfinished(self, user_id: str) -> list[str]:
        """Mark queued or running experiments of a previous process as interrupted."""
        done = []
        for record in self.list_experiments(user_id):
            if record.get("state") in ("queued", "running"):
                record["state"] = "interrupted"
                record["error"] = "The Gateway restarted while this experiment ran; it does not resume. Start a new experiment."
                self.save_experiment(user_id, record)
                done.append(record["experiment_id"])
        return done

    def user_ids_with_experiments(self) -> list[str]:
        users = self.paths.base_dir / "users"
        if not users.is_dir():
            return []
        return [d.name for d in users.iterdir() if (d / "harness_search" / "experiments").is_dir()]

    # Library ---------------------------------------------------------------------

    def _library_path(self, user_id: str) -> Path:
        return self.root(user_id) / "library.json"

    def lessons(self, user_id: str, *, project_id: str | None = None, setup: Mapping[str, Any] | None = None, before: str | None = None) -> list[dict[str, Any]]:
        """The owner's entries, of one project when it is given, oldest first.

        ``setup`` keeps those from an experiment that ran the same way, ``before``
        those that existed at that time.

        Entries with a ``status`` come from the earlier library of harnesses to
        approve and reuse. Some were refused and some hold no lesson, so they
        are left out.
        """
        with _LOCK:
            entries = _read(self._library_path(user_id), [])

        def wanted(entry: Mapping[str, Any]) -> bool:
            if "status" in entry or (project_id is not None and entry.get("project_id") != project_id):
                return False
            return (setup is None or entry.get("setup") == setup) and (before is None or entry.get("created_at", "") <= before)

        return [entry for entry in entries if wanted(entry)]

    def add_lesson(
        self,
        user_id: str,
        *,
        project_id: str | None,
        experiment_id: str,
        task: str,
        label: str,
        why: str,
        harness: surface.Tree,
        experience: Mapping[str, str],
        policy_projects: Sequence[str] = (),
        setup: Mapping[str, Any] | None = None,
        components: Set[str] = surface.NO_COMPONENTS,
        **evidence: Any,
    ) -> dict[str, Any]:
        """Store one entry. ``policy_projects`` are the projects whose data policy covers its text.

        ``setup`` says how the experiment ran (see ``setup_of``) and ``evidence``
        how the harness was adopted, so that a reader never takes a delivery by
        rule for an improvement.
        """
        surface.validate(harness, components)
        entry = {
            "lesson_id": new_id("hl"),
            "project_id": project_id or NO_PROJECT,
            "policy_projects": list(policy_projects),
            "experiment_id": experiment_id,
            "task": task,
            "label": label,
            "why": why,
            "harness": dict(harness),
            "experience": dict(experience),
            "setup": dict(setup or {}),
            **evidence,
            "created_at": now(),
        }
        with _LOCK:
            entries = _read(self._library_path(user_id), [])
            entries.append(entry)
            _atomic_write(self._library_path(user_id), entries)
        return entry

    def forget_lesson(self, user_id: str, lesson_id: str) -> bool:
        """Remove one entry, so that no later experiment reads it."""
        with _LOCK:
            entries = _read(self._library_path(user_id), [])
            kept = [entry for entry in entries if entry.get("lesson_id") != lesson_id]
            if len(kept) == len(entries):
                return False
            _atomic_write(self._library_path(user_id), kept)
        return True
