"""Experiment records and the per-owner, per-project harness library.

Everything lives under the owner's user directory, so one user's experiments
and lessons are never visible to another. Library entries move
``proposed -> approved -> revoked``; the active harness of a project is its most
recently approved entry that is not revoked, so revoking it returns the project
to the previous approved harness, or to none.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
import time
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from vassilflow.config.paths import Paths, get_paths
from vassilflow.harness_search import surface

_LOCK = threading.RLock()
NO_PROJECT = "_none"
EXPERIMENT_STATES = ("queued", "running", "succeeded", "failed", "cancelled", "interrupted")
LESSON_STATES = ("proposed", "approved", "revoked")


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(8)}"


def tree_hash(tree: surface.Tree) -> str:
    return hashlib.sha256(json.dumps(tree, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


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

    def lessons(self, user_id: str, *, project_id: str | None = None) -> list[dict[str, Any]]:
        with _LOCK:
            entries = _read(self._library_path(user_id), [])
        key = project_id or NO_PROJECT
        return [entry for entry in entries if project_id is None or entry.get("project_id") == key]

    def propose_lesson(self, user_id: str, *, project_id: str | None, experiment_id: str, harness: surface.Tree, base_harness: surface.Tree, experience: Mapping[str, str], evidence: Mapping[str, Any]) -> dict[str, Any]:
        surface.validate(harness)
        entry = {
            "lesson_id": new_id("hl"),
            "project_id": project_id or NO_PROJECT,
            "experiment_id": experiment_id,
            "status": "proposed",
            "harness": dict(harness),
            "content_hash": tree_hash(harness),
            "diff": surface.diff_summary(base_harness, harness),
            "experience": dict(experience),
            "evidence": dict(evidence),
            "created_at": now(),
            "decided_at": None,
            "reason": None,
        }
        with _LOCK:
            entries = _read(self._library_path(user_id), [])
            entries.append(entry)
            _atomic_write(self._library_path(user_id), entries)
        return entry

    def decide(self, user_id: str, lesson_id: str, *, action: str, content_hash: str | None = None, reason: str | None = None) -> dict[str, Any]:
        """Approve a proposed entry (bound to the hash the reviewer saw) or revoke an entry."""
        if action not in ("approve", "revoke"):
            raise ValueError("action must be approve or revoke")
        with _LOCK:
            entries = _read(self._library_path(user_id), [])
            for entry in entries:
                if entry.get("lesson_id") != lesson_id:
                    continue
                if action == "approve":
                    if entry["status"] != "proposed":
                        raise ValueError(f"only a proposed entry can be approved; this one is {entry['status']}")
                    if content_hash != entry.get("content_hash") or tree_hash(entry["harness"]) != entry.get("content_hash"):
                        raise ValueError("the harness changed since it was reviewed; reload it and approve the version you read")
                    entry["status"] = "approved"
                else:
                    if entry["status"] == "revoked":
                        raise ValueError("this entry is already revoked")
                    entry["status"] = "revoked"
                entry["decided_at"] = now()
                entry["reason"] = (reason or "")[:500] or None
                _atomic_write(self._library_path(user_id), entries)
                return entry
        raise KeyError(lesson_id)

    def active_harness(self, user_id: str, project_id: str | None) -> dict[str, Any] | None:
        """The project's most recently approved, unrevoked entry, or None."""
        approved = [entry for entry in self.lessons(user_id, project_id=project_id or NO_PROJECT) if entry.get("status") == "approved"]
        if not approved:
            return None
        # Ties within one second go to the later-created entry.
        entry = max(enumerate(approved), key=lambda pair: (pair[1].get("decided_at") or "", pair[0]))[1]
        try:
            surface.validate(entry["harness"])
        except (KeyError, ValueError):
            return None
        return entry
