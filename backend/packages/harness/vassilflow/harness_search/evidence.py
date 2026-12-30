"""Frozen seed copies, rollout file changes, and the evidence tree a session reads.

An experiment freezes the source thread's files once (the control). Every
rollout starts from a fresh copy of that freeze, so no rollout sees another's
work, and a rollout's changes are measured against the same freeze.

Evidence is served as files, complete, and the prompt is a short pointer to
them, as in the reference method: nothing is shortened to fit a prompt.
"""

from __future__ import annotations

import csv
import difflib
import hashlib
import io
import json
import logging
import os
import secrets
import shutil
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from vassilflow.config.app_config import peek_loaded_app_config
from vassilflow.constants import BROWSER_FRAMES_DIRNAME, MCP_INTERNAL_DIRNAME, TOOL_RESULTS_DIRNAME
from vassilflow.harness_search import overlay, surface
from vassilflow.harness_search.selection import RunView

logger = logging.getLogger(__name__)

SEED_SECTIONS = ("workspace", "uploads", "outputs")
MAX_SEED_FILES = 5000
MAX_SEED_BYTES = 300 * 1024 * 1024
_MAX_DIFF_CHARS = 12_000
# A line diff takes quadratic time, so a larger file or edit gets none; the file itself is still given.
MAX_DIFF_BYTES = 2 * 1024 * 1024
MAX_DIFF_LINES = 4_000
_MAX_CHANGES_MD = 120_000
_SKIP_DIRS = frozenset({".git", "node_modules", "__pycache__", ".venv", "venv"})
_INTERNAL_DIRS = frozenset({TOOL_RESULTS_DIRNAME, BROWSER_FRAMES_DIRNAME, MCP_INTERNAL_DIRNAME})


class SeedTooLargeError(ValueError):
    """The source thread holds more than an experiment copies per rollout."""


class UnsafeTargetError(ValueError):
    """A changed file cannot go where it belongs. Nothing was written."""


def _internal_dirs() -> frozenset[str]:
    """Folders directly below a section that the harness writes for itself, such as stored tool outputs."""
    config = peek_loaded_app_config()
    return _INTERNAL_DIRS | {config.tool_output.storage_subdir} if config else _INTERNAL_DIRS


def iter_files(root: Path, *, internal: bool = False) -> Iterable[Path]:
    """Every regular file below the section ``root``; the harness's own only with ``internal``.

    Links are left out: they may lead out of it.
    """
    if not root.is_dir():
        return
    own = frozenset() if internal else _internal_dirs()
    found: list[Path] = []
    for folder, folders, names in os.walk(root):
        # An installed package tree can hold far more files than the work itself.
        skip = _SKIP_DIRS | own if Path(folder) == root else _SKIP_DIRS
        folders[:] = [name for name in folders if name not in skip and not os.path.isjunction(Path(folder, name))]
        found += [Path(folder, name) for name in names if name not in _SKIP_DIRS]
    yield from (path for path in sorted(found) if path.is_file() and not path.is_symlink())


def snapshot_seed(user_data_dir: Path, dest: Path) -> dict[str, int]:
    """Copy the source thread's files into ``dest``; refuse a copy larger than the caps."""
    count = size = 0
    plan: list[tuple[Path, Path]] = []
    for section in SEED_SECTIONS:
        root = user_data_dir / section
        # A task may point at a tool output that was stored in the source thread.
        for path in iter_files(root, internal=True):
            rel = path.relative_to(root)
            if section == "uploads" and rel.parts and rel.parts[0] in (overlay.SKILLS_UPLOAD_SUBDIR, overlay.SCRIPTS_UPLOAD_SUBDIR):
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
    """Fill a fresh rollout thread from the freeze and place the harness's skill and script files."""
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
        for rel in surface.script_names(tree):
            _write(user_data_dir / "uploads" / overlay.script_upload_path(rel), tree[rel])


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def changed_files(seed_dir: Path, user_data_dir: Path) -> list[str]:
    """Paths (``workspace/...`` or ``outputs/...``) that differ from the freeze, deletions included.

    Files the harness keeps for itself are no work of the agent and never count.
    """
    out: list[str] = []
    for section in ("workspace", "outputs"):
        before = {p.relative_to(seed_dir / section).as_posix(): p for p in iter_files(seed_dir / section)}
        after = {p.relative_to(user_data_dir / section).as_posix(): p for p in iter_files(user_data_dir / section)}
        for rel in sorted(set(before) | set(after)):
            a, b = before.get(rel), after.get(rel)
            if a is None or b is None or a.stat().st_size != b.stat().st_size or _digest(a) != _digest(b):
                out.append(f"{section}/{rel}")
    return out


def _check_targets(changed: Sequence[str], gone: set[str], dst_root: Path) -> None:
    """Refuse a set of changes of which one cannot be written, before any of them is."""
    root = dst_root.resolve()
    for rel in changed:
        dst = dst_root / rel
        # An agent may have made a link in the target that leads out of it.
        if not dst.resolve().is_relative_to(root):
            raise UnsafeTargetError(f"{rel} leads out of the thread's files")
        if rel in gone:
            continue
        for parent in PurePosixPath(rel).parents:
            if parent.as_posix() not in gone and (dst_root / parent).is_file():
                raise UnsafeTargetError(f"{rel} needs a folder, but {parent} is a file")
        if dst.is_dir():
            inside = (Path(folder, name).relative_to(dst_root).as_posix() for folder, _, names in os.walk(dst) for name in names)
            if other := next((path for path in inside if path not in gone), None):
                raise UnsafeTargetError(f"{rel} is a folder there, with {other} in it")


def _replace(src: Path, dst: Path) -> None:
    """Copy a file into place in one step, so a failure leaves the old one whole."""
    if dst.is_dir():
        # Checked before: only empty folders are left in it.
        for folder, _, _ in os.walk(dst, topdown=False):
            os.rmdir(folder)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{secrets.token_hex(6)}.tmp")
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
    finally:
        tmp.unlink(missing_ok=True)


def copy_changes(changed: Iterable[str], src_root: Path, dst_root: Path) -> None:
    """Make ``dst_root`` hold what ``src_root`` has for each path; a file missing there is deleted here."""
    changed = list(changed)
    gone = {rel for rel in changed if not (src_root / rel).is_file()}
    _check_targets(changed, gone, dst_root)
    # Deletions first: a file may take the place of a folder, or the other way round.
    for rel in changed:
        if rel in gone and (dst_root / rel).is_file():
            (dst_root / rel).unlink()
    for rel in changed:
        if rel not in gone and not _same(src_root / rel, dst_root / rel):
            _replace(src_root / rel, dst_root / rel)


def keep_result(view: RunView, user_data_dir: Path, dest: Path) -> None:
    """Freeze what a rollout changed, so that nothing done to its thread later can alter the result."""
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    view.deleted = [rel for rel in view.changed if not (user_data_dir / rel).is_file()]
    copy_changes([rel for rel in view.changed if rel not in view.deleted], user_data_dir, dest)


def result_is_whole(changed: Iterable[str], deleted: Iterable[str], result_dir: Path) -> bool:
    """Whether every changed file is still there. A missing one must never read as a deletion."""
    removed = set(deleted)
    return result_dir.is_dir() and all((result_dir / rel).is_file() != (rel in removed) for rel in changed)


def put_changes(changed: Sequence[str], src_root: Path, dst_root: Path, kept_dir: Path) -> None:
    """``copy_changes`` that first saves what it replaces, and undoes itself when a file cannot be written."""
    _check_targets(changed, {rel for rel in changed if not (src_root / rel).is_file()}, dst_root)
    try:
        kept_dir.mkdir(parents=True)
        copy_changes([rel for rel in changed if (dst_root / rel).is_file()], dst_root, kept_dir)
    except BaseException:
        # Nothing was replaced yet, and an incomplete copy must not be used to restore.
        shutil.rmtree(kept_dir, ignore_errors=True)
        raise
    try:
        copy_changes(changed, src_root, dst_root)
    except BaseException:
        undo_changes(changed, dst_root, kept_dir)
        raise


def undo_changes(changed: Sequence[str], dst_root: Path, kept_dir: Path) -> None:
    """Bring back what ``put_changes`` replaced. The saved files stay when that fails."""
    try:
        copy_changes(changed, kept_dir, dst_root)
    except (OSError, UnsafeTargetError):
        logger.exception("Could not restore every file; the originals are in %s", kept_dir)
    else:
        shutil.rmtree(kept_dir, ignore_errors=True)


def _same(a: Path, b: Path) -> bool:
    if not a.is_file() or not b.is_file():
        return a.is_file() == b.is_file()
    return a.stat().st_size == b.stat().st_size and a.read_bytes() == b.read_bytes()


def merge_conflicts(changed: Iterable[str], ahead: Iterable[str], child_home: Path, parent_home: Path) -> list[str]:
    """The child's changes that clash with a change on the parent's side since the copy was made.

    Two versions of one file clash, and so does a file on one side where the
    other side now has a folder.
    """
    both = set(ahead)
    files = {rel for rel in both if (parent_home / rel).is_file()}
    folders = {parent.as_posix() for rel in files for parent in PurePosixPath(rel).parents}

    def clash(rel: str) -> bool:
        if rel in both and not _same(child_home / rel, parent_home / rel):
            return True
        return (child_home / rel).is_file() and (rel in folders or any(parent.as_posix() in files for parent in PurePosixPath(rel).parents))

    return [rel for rel in changed if clash(rel)]


def _read(path: Path) -> list[str] | None:
    try:
        return path.read_text(encoding="utf-8").splitlines(keepends=True)
    except (OSError, UnicodeDecodeError):
        return None


def _diff(before: list[str], after: list[str], rel: str) -> list[str] | None:
    """The lines of a unified diff, or None when the edited part is too long to compare."""
    short = min(len(before), len(after))
    head = next((i for i in range(short) if before[i] != after[i]), short)
    tail = next((i for i in range(short - head) if before[-1 - i] != after[-1 - i]), short - head)
    if max(len(before), len(after)) - head - tail > MAX_DIFF_LINES:
        return None
    return list(difflib.unified_diff(before, after, f"before/{rel}", f"after/{rel}"))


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
        lines = _diff(before or [], after or [], rel)
        if lines is None:
            parts += ["", f"## {rel}", "(the edited part is too long for a diff; read the file)"]
            continue
        diff = "".join(lines)
        if len(diff) > _MAX_DIFF_CHARS:
            diff = diff[:_MAX_DIFF_CHARS] + "\n[... diff cut by the renderer ...]\n"
        parts += ["", f"## {rel}", "```diff", diff.rstrip(), "```"]
    text = "\n".join(parts) + "\n"
    return text if len(text) <= _MAX_CHANGES_MD else text[:_MAX_CHANGES_MD] + "\n[... cut by the renderer ...]\n"


@dataclass
class RolloutEvidence:
    view: RunView
    trajectory: str
    user_data_dir: Path


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def file_change(rel: str, seed_dir: Path, user_data_dir: Path) -> dict[str, object]:
    """How one changed file differs from the freeze; ``diff`` is None when no text diff can be made."""
    before, after = seed_dir / rel, user_data_dir / rel
    status = "deleted" if not after.is_file() else "changed" if before.is_file() else "added"
    size = after.stat().st_size if after.is_file() else 0
    diff = None
    if max(size, before.stat().st_size if before.is_file() else 0) <= MAX_DIFF_BYTES:
        old = _read(before) if before.is_file() else []
        new = _read(after) if after.is_file() else []
        lines = _diff(old, new, rel) if old is not None and new is not None else None
        if lines is not None:
            diff = "".join(line if line.endswith("\n") else f"{line}\n\\ No newline at end of file\n" for line in lines)
    return {"path": rel, "status": status, "bytes": size, "diff": diff}


def write_deliverable(dest: Path, view: RunView, seed_dir: Path, user_data_dir: Path) -> None:
    """What one rollout produced: the file set with the host's checks, the answer, the files and the edits."""
    changes = [file_change(rel, seed_dir, user_data_dir) for rel in view.changed]
    _write(
        dest / "INDEX.md",
        "\n".join(
            [
                "# Host checks",
                "",
                *verification_lines(view),
                "",
                f"# Files this run added, changed or deleted ({len(changes)})",
                "",
                *([f"- `{change['path']}` ({change['status']}, {change['bytes']:,} bytes{', no diff made' if change['status'] == 'changed' and change['diff'] is None else ''})" for change in changes] or ["(none)"]),
                "",
                "`files/` holds each of them complete, as the run left it. `changes.diff` holds the edits to files that existed before." if changes else "",
                "`final_reply.md` holds the answer in the chat." if view.final_text.strip() else "The run ended without an answer in the chat.",
                "",
            ]
        ),
    )
    if view.final_text.strip():
        _write(dest / "final_reply.md", view.final_text)
    if edits := "".join(str(change["diff"]) for change in changes if change["status"] == "changed" and change["diff"]):
        _write(dest / "changes.diff", edits)
    for rel in view.changed:
        src = user_data_dir / rel
        if src.is_file():
            target = dest / "files" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)


# Points of difference that one file lists; more says the results have little in common.
MAX_DIFFERENCES = 200
_MAX_CELL = 160


def _short(value: str) -> str:
    value = " ".join(value.split())
    return value if len(value) <= _MAX_CELL else value[: _MAX_CELL - 1] + "…"


def _table(text: str, delimiter: str) -> tuple[list[str], dict[str, list[str]]] | None:
    """A table's header and its rows by first column, or by the first two; None when neither names a row."""
    try:
        rows = [row for row in csv.reader(io.StringIO(text), delimiter=delimiter) if any(cell.strip() for cell in row)]
    except csv.Error:
        return None
    if len(rows) < 2 or len(rows[0]) < 2:
        return None
    for width in (1, 2):
        keyed = {" / ".join(cell.strip() for cell in row[:width]): row for row in rows[1:]}
        if len(keyed) == len(rows) - 1:
            return rows[0], keyed
    return None


def _flat(value: Any, path: str = "$") -> dict[str, str]:
    if isinstance(value, Mapping) and value:
        return {key: text for name, item in value.items() for key, text in _flat(item, f"{path}.{name}").items()}
    if isinstance(value, list) and value:
        return {key: text for index, item in enumerate(value) for key, text in _flat(item, f"{path}[{index}]").items()}
    return {path: json.dumps(value, ensure_ascii=False)}


def _cells(rel: str, text: str) -> dict[str, str] | None:
    """The file as named values, when its form gives them names."""
    kind = PurePosixPath(rel).suffix.lower()
    if kind == ".json":
        try:
            return _flat(json.loads(text))
        except (ValueError, RecursionError):
            return None
    if kind not in (".csv", ".tsv") or (table := _table(text, "\t" if kind == ".tsv" else ",")) is None:
        return None
    header, rows = table
    cells = {"columns": ", ".join(header), "row order": ", ".join(rows)}
    for key, row in rows.items():
        cells |= {f"row {key}, {header[i] if i < len(header) else f'column {i + 1}'}": cell for i, cell in enumerate(row)}
    return cells


def _compare(rel: str, texts: Mapping[str, str]) -> list[str]:
    named = {label: _cells(rel, text) for label, text in texts.items()}
    if all(cells is not None for cells in named.values()):
        order = list(dict.fromkeys(name for cells in named.values() for name in cells or {}))
        points = [(name, {label: (cells or {}).get(name) for label, cells in named.items()}) for name in order]
        points = [(name, values) for name, values in points if len(set(values.values())) > 1]
        lines = ["- " + name + ": " + "; ".join(f"{label} has {'nothing' if value is None else repr(_short(value))}" for label, value in values.items()) for name, values in points[:MAX_DIFFERENCES]]
        # The bytes differ and no value does: spacing, line ends or number form.
        return (lines or ["- the values are the same; only their form in the file differs"]) + ([f"- and {len(points) - MAX_DIFFERENCES} more"] if len(points) > MAX_DIFFERENCES else [])
    first, *others = texts
    out: list[str] = []
    for label in others:
        if texts[label] == texts[first]:
            out.append(f"{label} is the same as {first}.")
            continue
        lines = _diff(texts[first].splitlines(keepends=True), texts[label].splitlines(keepends=True), rel)
        diff = "".join(line if line.endswith("\n") else f"{line}\n" for line in lines) if lines is not None else ""
        diff = diff.replace(f"before/{rel}", f"{first}/{rel}").replace(f"after/{rel}", f"{label}/{rel}")
        out += ["```diff", diff[:_MAX_DIFF_CHARS].rstrip() + ("\n[... diff cut by the renderer ...]" if len(diff) > _MAX_DIFF_CHARS else ""), "```"] if diff else [f"{label} differs from {first} too much for a diff; read both."]
    return out


def differences_markdown(results: Mapping[str, RolloutEvidence]) -> str:
    """Where the results differ, by plain comparison: which files, and in them which values or lines. No judgement."""
    parts = ["# Differences", "", "Worked out by the host. It says where the results differ, never which one is right.", ""]
    count = 0
    for rel in sorted({rel for ev in results.values() for rel in ev.view.changed}):
        paths = {label: ev.user_data_dir / rel for label, ev in results.items()}
        there = {label: path for label, path in paths.items() if path.is_file()}
        section: list[str] = []
        if absent := [label for label in results if label not in there]:
            section.append(f"- not left by {', '.join(absent)}" + (f"; left by {', '.join(there)}" if there else ""))
        if len({_digest(path) for path in there.values()}) > 1:
            texts = {label: "".join(lines) for label, path in there.items() if path.stat().st_size <= MAX_DIFF_BYTES and (lines := _read(path)) is not None}
            section += _compare(rel, texts) if len(texts) == len(there) else ["- the files differ; they are not text or too large to compare here"]
        if section:
            count += 1
            parts += [f"## {rel}", *section, ""]
    answers = {label: " ".join(ev.view.final_text.split()) for label, ev in results.items()}
    if not any(ev.view.changed for ev in results.values()) and len(set(answers.values())) > 1:
        count += 1
        parts += ["## The answers in the chat", *_compare("final_reply.md", {label: ev.view.final_text for label, ev in results.items()}), ""]
    if not count:
        parts += ["None: the results are the same in every file.", ""]
    text = "\n".join(parts)
    return text if len(text) <= _MAX_CHANGES_MD else text[:_MAX_CHANGES_MD] + "\n[... cut by the renderer ...]\n"


def library_evidence(entry: Mapping[str, Any]) -> str:
    """How far an entry's adoption is evidence. Empty for entries from before this was recorded."""
    if "compared" not in entry:
        return ""
    if not entry["compared"]:
        return "- evidence: NOT COMPARED. This was the only result to deliver, so its adoption shows no improvement."
    return "- evidence: a session that did not know the origin chose its result among several. One choice on one task, no measured gain."


def write_library(dest: Path, entries: Sequence[Mapping[str, Any]]) -> None:
    """The harnesses adopted for earlier requests of the project, whole, with what each taught."""
    rows = [
        "# Library",
        "",
        "Each entry is an earlier task in THIS project whose harness was chosen, stored with its FULL component tree and why it was picked. Browse this index, then open the entries that look relevant to the matter in front of you.",
        "",
    ]
    for entry in entries:
        name, experience = entry["lesson_id"], entry["experience"]
        root = dest / "harnesses" / name
        surface.write_tree(entry["harness"], root / "harness")
        lines = [f"# {name}", "", "## The task", str(entry.get("task") or "").strip(), "", f"- adopted: `{entry.get('label')}`", ""]
        if evidence_line := library_evidence(entry):
            lines += [evidence_line, ""]
        if entry.get("why"):
            lines += ["## Why this was chosen", str(entry["why"]).strip(), ""]
        if experience.get("edits"):
            lines += ["## What each edit did", str(experience["edits"]).strip(), ""]
        lines += ["## Transferable lesson", *(f"- **{key}**: {experience[key]}" for key in ("cue", "lesson", "evidence", "confidence") if experience.get(key)), ""]
        _write(root / "EXPERIENCE.md", "\n".join(lines))
        rows += [f"## `harnesses/{name}/`", f"- harness: `harnesses/{name}/harness/`", f"- why:     `harnesses/{name}/EXPERIENCE.md`", f"- cue:     {experience['cue']}", ""]
    _write(dest / "INDEX.md", "\n".join(rows))


def build_context(
    root: Path,
    *,
    task: str,
    seed_dir: Path,
    harness: surface.Tree,
    rollouts: Sequence[RolloutEvidence],
    pool: Sequence[tuple[str, surface.Tree, RolloutEvidence]] = (),
    decisions: Mapping[str, str] | None = None,
    library: Sequence[Mapping[str, Any]] = (),
    base_harness: surface.Tree | None = None,
    adoption: Mapping[str, Any] | None = None,
    differences: bool = False,
) -> str:
    """Write the evidence tree under ``root`` and return the layout text that names only what exists.

    The host adds the frozen project as ``source/`` when it copies the tree into
    a session, so a large project is not copied twice.
    """
    if root.exists():
        shutil.rmtree(root)
    _write(root / "task.md", task)
    surface.write_tree(harness, root / "harness")
    layout = [
        "context/task.md                  the task as the agent received it",
        "context/source/                  the files every run started from: workspace/, uploads/, outputs/",
        f"context/harness/                 the harness {'that was adopted' if adoption is not None else 'you are editing'}",
    ]
    for label, notes in (decisions or {}).items():
        _write(root / "decisions" / f"{label}.md", notes or "No decision notes returned.")
    if decisions:
        layout.append("context/decisions/               earlier edits and composition decisions")
    for ev in rollouts:
        _write(root / "rollouts" / f"{ev.view.label}.md", ev.trajectory or "(no messages)")
        write_deliverable(root / "deliverables" / ev.view.label, ev.view, seed_dir, ev.user_data_dir)
    if rollouts:
        layout.append("context/rollouts/                FULL trajectories: " + ", ".join(f"{ev.view.label}.md" for ev in rollouts))
        layout.append("context/deliverables/<label>/    what each rollout produced: INDEX.md first, then final_reply.md, files/, changes.diff")
    if differences:
        _write(root / "differences.md", differences_markdown({ev.view.label: ev for ev in [*rollouts, *(ev for _, _, ev in pool)]}))
        layout.append("context/differences.md           every place where the results differ, by plain comparison -- read it first")
    for label, tree, ev in pool:
        dest = root / "pool" / label
        surface.write_tree(tree, dest / "harness")
        _write(dest / "harness.diff", surface.unified(harness, tree, label=label))
        _write(dest / "rollout.md", ev.trajectory or "(no messages)")
        write_deliverable(dest / "produced", ev.view, seed_dir, ev.user_data_dir)
    if pool:
        layout.append(f"context/pool/<label>/            {len(pool)} candidates ({', '.join(label for label, _, _ in pool)}): harness/, harness.diff against context/harness/, rollout.md, produced/")
    if base_harness is not None:
        surface.write_tree(base_harness, root / "base_harness")
        layout.append("context/base_harness/            the unmodified harness")
    if adoption is not None:
        _write(root / "adoption.json", json.dumps(adoption, ensure_ascii=False, indent=2) + "\n")
        layout.append("context/adoption.json            what was adopted, and the anonymous ids of the selection")
    if library:
        write_library(root / "library", library)
        layout.append("context/library/                 earlier tasks in this project -- browse INDEX.md first, then open what looks relevant")
    return "\n".join(layout)


def build_selection_context(root: Path, *, task: str, seed_dir: Path, candidates: Mapping[str, RolloutEvidence], differences: bool = False) -> None:
    """Write the task and the anonymised results; ``candidates`` maps an anonymous id to its rollout."""
    if root.exists():
        shutil.rmtree(root)
    _write(root / "task.md", task)
    for anon, ev in candidates.items():
        write_deliverable(root / "candidates" / anon, ev.view, seed_dir, ev.user_data_dir)
    if differences:
        _write(root / "differences.md", differences_markdown(candidates))


def copy_source(seed_dir: Path, dest: Path) -> None:
    """Give a session the frozen files that every rollout started from."""
    for section in SEED_SECTIONS:
        if (seed_dir / section).is_dir():
            shutil.copytree(seed_dir / section, dest / section, dirs_exist_ok=True)
