"""Frozen seed copies, rollout file changes, and the evidence tree a session reads.

An experiment freezes the source thread's files once (the control). Every
rollout starts from a fresh copy of that freeze, so no rollout sees another's
work, and a rollout's changes are measured against the same freeze.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import shutil
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from vassilflow.harness_search import overlay, surface
from vassilflow.harness_search.selection import RunView

SEED_SECTIONS = ("workspace", "uploads", "outputs")
MAX_SEED_FILES = 5000
MAX_SEED_BYTES = 300 * 1024 * 1024
_MAX_DIFF_CHARS = 12_000
_MAX_CHANGES_MD = 120_000
_SKIP_DIRS = frozenset({".git", "node_modules", "__pycache__", ".venv", "venv"})


class SeedTooLargeError(ValueError):
    """The source thread holds more than an experiment copies per rollout."""


def iter_files(root: Path) -> Iterable[Path]:
    if not root.is_dir():
        return
    found: list[Path] = []
    for folder, folders, names in os.walk(root):
        # An installed package tree can hold far more files than the work itself.
        folders[:] = [name for name in folders if name not in _SKIP_DIRS]
        found += [Path(folder, name) for name in names if name not in _SKIP_DIRS]
    yield from (path for path in sorted(found) if path.is_file() and not path.is_symlink())


def snapshot_seed(user_data_dir: Path, dest: Path) -> dict[str, int]:
    """Copy the source thread's files into ``dest``; refuse a copy larger than the caps."""
    count = size = 0
    plan: list[tuple[Path, Path]] = []
    for section in SEED_SECTIONS:
        root = user_data_dir / section
        for path in iter_files(root):
            rel = path.relative_to(root)
            if section == "uploads" and rel.parts and rel.parts[0] == overlay.SKILLS_UPLOAD_SUBDIR:
                continue
            count += 1
            size += path.stat().st_size
            if count > MAX_SEED_FILES or size > MAX_SEED_BYTES:
                raise SeedTooLargeError(f"the source thread holds more than {MAX_SEED_FILES} files or {MAX_SEED_BYTES // (1024 * 1024)} MB")
            plan.append((path, dest / section / rel))
    for src, target in plan:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
    for section in SEED_SECTIONS:
        (dest / section).mkdir(parents=True, exist_ok=True)
    return {"files": count, "bytes": size}


def seed_thread(seed_dir: Path, user_data_dir: Path, tree: surface.Tree | None) -> None:
    """Fill a fresh rollout thread from the freeze and place the harness's skill files."""
    for section in SEED_SECTIONS:
        src = seed_dir / section
        target = user_data_dir / section
        target.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, target, dirs_exist_ok=True)
    if tree:
        for name in surface.skill_names(tree):
            path = user_data_dir / "uploads" / overlay.SKILLS_UPLOAD_SUBDIR / name / "SKILL.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(tree[surface.skill_path(name)], encoding="utf-8", newline="\n")


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def changed_files(seed_dir: Path, user_data_dir: Path) -> list[str]:
    """Paths (``workspace/...`` or ``outputs/...``) that differ from the freeze, deletions included."""
    out: list[str] = []
    for section in ("workspace", "outputs"):
        before = {p.relative_to(seed_dir / section).as_posix(): p for p in iter_files(seed_dir / section)}
        after = {p.relative_to(user_data_dir / section).as_posix(): p for p in iter_files(user_data_dir / section)}
        for rel in sorted(set(before) | set(after)):
            a, b = before.get(rel), after.get(rel)
            if a is None or b is None or a.stat().st_size != b.stat().st_size or _digest(a) != _digest(b):
                out.append(f"{section}/{rel}")
    return out


def _read(path: Path) -> list[str] | None:
    try:
        return path.read_text(encoding="utf-8").splitlines(keepends=True)
    except (OSError, UnicodeDecodeError):
        return None


def _count(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def verification_lines(view: RunView) -> list[str]:
    v = view.verification or {}
    lines = [
        f"- run status: {view.status}" + (f" (stop reason: {view.stop_reason})" if view.stop_reason else ""),
        f"- host verdict: {v.get('verdict', 'unavailable')}" + (f" ({', '.join(v.get('reasons') or [])})" if v.get("reasons") else ""),
        f"- files written: {v.get('files_written', 0)}, syntax-checked: {v.get('files_checked', 0)}, failing: {v.get('files_failing_count', 0)}, missing local references: {v.get('missing_references_count', 0)}",
    ]
    tests = v.get("tests") if isinstance(v.get("tests"), Mapping) else {}
    if tests:
        # The counts cover the whole run, so a failure that was fixed later is in them.
        after = tests.get("after_last_write")
        ran = _count(tests.get("passed")) + _count(tests.get("failed"))
        lines.append(f"- test result on the final files: {after or ('unknown, files were written after the last test run' if ran else 'none, no tests ran')}")
        if ran:
            lines.append(f"- test runs during the whole run, before and after edits: {_count(tests.get('passed'))} passed, {_count(tests.get('failed'))} failed")
    for item in v.get("files_failing") or []:
        lines.append(f"  - failing: {item.get('path')}: {item.get('error')}")
    for item in v.get("missing_references") or []:
        lines.append(f"  - {item.get('path')} refers to missing {item.get('missing')}")
    for item in v.get("api_mismatches") or []:
        lines.append(f"  - {item.get('path')} calls an undeclared API route: {item.get('call')}")
    if view.error:
        lines.append(f"- error: {view.error[:400]}")
    return lines


def changes_markdown(view: RunView, seed_dir: Path, user_data_dir: Path) -> str:
    """The host's checks and a bounded diff of every changed file."""
    parts = ["# Host checks", "", *verification_lines(view), "", f"# Changed files ({len(view.changed)})", ""]
    parts += [f"- {rel}" for rel in view.changed] or ["(none)"]
    for rel in view.changed:
        before, after = _read(seed_dir / rel), _read(user_data_dir / rel)
        if before is None and (seed_dir / rel).exists() or after is None and (user_data_dir / rel).exists():
            parts += ["", f"## {rel}", "(binary file)"]
            continue
        diff = "".join(difflib.unified_diff(before or [], after or [], f"before/{rel}", f"after/{rel}"))
        if len(diff) > _MAX_DIFF_CHARS:
            diff = diff[:_MAX_DIFF_CHARS] + "\n[... diff cut by the renderer ...]\n"
        parts += ["", f"## {rel}", "```diff", diff.rstrip(), "```"]
    text = "\n".join(parts) + "\n"
    return text if len(text) <= _MAX_CHANGES_MD else text[:_MAX_CHANGES_MD] + "\n[... cut by the renderer ...]\n"


@dataclass
class RolloutEvidence:
    view: RunView
    trajectory: str
    changes: str
    harness: surface.Tree | None = None
    notes: str = ""


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_rollout(dest: Path, ev: RolloutEvidence) -> None:
    _write(dest / "trajectory.md", ev.trajectory or "(no messages)")
    _write(dest / "changes.md", ev.changes)
    _write(dest / "outcome.json", json.dumps({key: value for key, value in ev.view.to_dict().items() if key not in ("final_text",)}, ensure_ascii=False, indent=2))
    if ev.view.final_text:
        _write(dest / "final_reply.md", ev.view.final_text)


def build_context(
    root: Path,
    *,
    task: str,
    harness: surface.Tree,
    base: Sequence[RolloutEvidence],
    base_harness: surface.Tree | None = None,
    pool: Sequence[RolloutEvidence] = (),
    library: Sequence[Mapping[str, object]] = (),
) -> str:
    """Write the evidence tree under ``root`` and return the layout text describing it."""
    if root.exists():
        shutil.rmtree(root)
    _write(root / "task.md", task)
    surface.write_tree(harness, root / "harness")
    layout = ["    context/task.md                    the request, verbatim", "    context/harness/                   the harness you edit"]
    if base_harness is not None:
        surface.write_tree(base_harness, root / "base_harness")
        layout.append("    context/base_harness/              the unmodified harness")
    for ev in base:
        write_rollout(root / "rollouts" / ev.view.label, ev)
    if base:
        layout.append("    context/rollouts/<label>/          base rollouts: trajectory.md, changes.md (host checks + diff), outcome.json")
    for ev in pool:
        dest = root / "pool" / ev.view.label
        write_rollout(dest, ev)
        if ev.harness is not None:
            surface.write_tree(ev.harness, dest / "harness")
        _write(dest / "notes.md", ev.notes or "(no notes)")
    if pool:
        layout.append("    context/pool/<label>/              candidates: harness/, notes.md, and its rollout's files")
    for index, entry in enumerate(library, 1):
        _write(root / "library" / f"{index:02d}.json", json.dumps(entry, ensure_ascii=False, indent=2))
    if library:
        layout.append("    context/library/                   approved entries from earlier experiments in this project")
    return "\n".join(layout)


def build_selection_context(root: Path, *, task: str, seed_dir: Path, candidates: Mapping[str, tuple[RunView, Path]]) -> None:
    """Write task, source and anonymised candidates; ``candidates`` maps anon id -> (view, its user-data dir)."""
    if root.exists():
        shutil.rmtree(root)
    _write(root / "task.md", task)
    if (seed_dir / "workspace").is_dir():
        shutil.copytree(seed_dir / "workspace", root / "source", dirs_exist_ok=True, ignore=shutil.ignore_patterns(*_SKIP_DIRS))
    for anon, (view, user_data_dir) in candidates.items():
        dest = root / "candidates" / anon
        _write(dest / "changes.md", changes_markdown(view, seed_dir, user_data_dir))
        for rel in view.changed:
            src = user_data_dir / rel
            if src.is_file():
                target = dest / "files" / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target)
