"""What one rollout left, judged by the host alone.

A run that ended says little about its product. This module keeps the questions
apart: did the run end by itself, did it leave anything, is that a whole answer
to the request, and did a check confirm it. Only a ``valid`` product may be
offered; its owner can still open and take a ``partial`` or ``invalid`` one.

No model takes part and nothing here says how good a result is.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import zipfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Final

from vassilflow.config.paths import VIRTUAL_PATH_PREFIX
from vassilflow.harness_search.selection import RunView
from vassilflow.runtime.runs.verification import is_budget_stop

NONE: Final = "none"
PARTIAL: Final = "partial"
INVALID: Final = "invalid"
VALID: Final = "valid"

MAX_REQUIRED = 50
_MAX_PARSED = 20 * 1024 * 1024
_OFFICE = frozenset({".xlsx", ".docx", ".pptx", ".xlsm", ".zip"})
_SECTION = r"(?:workspace|outputs)"
_PATH = re.compile(rf"(?:{re.escape(VIRTUAL_PATH_PREFIX)}/|(?<![\w/.\-]))({_SECTION}/(?:[\w\-]+(?:\.[\w\-]+)*/)*[\w\-]+(?:\.[\w\-]+)+)", re.UNICODE)
# "Write to /mnt/user-data/outputs:", with the names in the list below it.
_FOLDER = re.compile(rf"(?:{re.escape(VIRTUAL_PATH_PREFIX)}/|(?<![\w/.\-]))outputs/?(?![\w/\-]|\.\w)")
_LISTED = re.compile(r"\s*(?:[-*•]|\d+[.)])\s+`(?:\./)?([\w\-]+(?:\.[\w\-]+)+)`")
_SENTENCE = re.compile(r"[.!?](?:\s|$)|\n")
# A path after one of these words may be forbidden or one of several choices, so its absence proves nothing.
_UNSURE = re.compile(r"\b(?:not|never|don't|without|unless|if|or|either|optional|optionally|không|đừng|chớ|nếu|hoặc|tùy chọn)\b", re.IGNORECASE)
# The run did not get to its end, as opposed to ending with something broken.
_UNFINISHED = frozenset({"stopped_early", "missing_file", "unchanged_file", "no_file", "no_answer"})


class RequiredFileError(ValueError):
    """A file the owner asked for is not a path below workspace/ or outputs/."""


@dataclass(frozen=True)
class Contract:
    """What the request calls for, as far as the host can tell."""

    required: tuple[str, ...] = ()
    files: bool = False
    # Who says so: the owner, the request's text, or what the unmodified agent did with it.
    source: str = "none"

    def to_dict(self) -> dict[str, Any]:
        return {"required": list(self.required), "files": self.files, "source": self.source}


def required_path(path: str) -> str:
    """``outputs/report.csv`` for any spelling of it that names a file of the thread."""
    rel = str(path).strip().replace("\\", "/").removeprefix(f"{VIRTUAL_PATH_PREFIX}/").removeprefix("./")
    parts = rel.split("/")
    if len(rel) > 300 or len(parts) < 2 or parts[0] not in ("workspace", "outputs") or any(part in ("", ".", "..") for part in parts) or ":" in rel:
        raise RequiredFileError(f"{path!r} is not a file below workspace/ or outputs/")
    return rel


def read_request(task: str, seed_dir: Path, *, required: Sequence[str] = ()) -> Contract:
    """The files that the owner named, or else those that the request plainly asks to be made."""
    if required:
        return Contract(required=tuple(dict.fromkeys(required_path(path) for path in required)), files=True, source="owner")
    named: list[str] = []
    mentioned = False

    def plain(position: int) -> bool:
        return not _UNSURE.search(_SENTENCE.split(task[:position])[-1])

    for match in _PATH.finditer(task):
        rel = match.group(1)
        if (seed_dir / rel).exists():
            continue
        mentioned = mentioned or rel.startswith("outputs/")
        if rel not in named and plain(match.start()):
            named.append(rel)
    for match in _FOLDER.finditer(task):
        if not plain(match.start()):
            continue
        rest, _, below = task[match.end() :].partition("\n")
        mentioned = True
        if rest.strip() == ":":
            named += [rel for name in _listed(below) if (rel := f"outputs/{name}") not in named]
    return Contract(required=tuple(named[:MAX_REQUIRED]), files=bool(named) or mentioned, source="request" if named or mentioned else "none")


def _listed(text: str) -> list[str]:
    """The files that head the items of the list with which ``text`` begins."""
    names = []
    for line in text.splitlines():
        if match := _LISTED.match(line):
            names.append(match.group(1))
        elif names and line.strip() and not line.startswith((" ", "\t")):
            break
        elif not names and line.strip():
            break
    return names


def learn_from_runs(contract: Contract, bases: Iterable[RunView], seed_dir: Path) -> Contract:
    """Files belong to the answer when most finished runs of the unmodified agent left some.

    Not all of them have to: one that gave up says nothing about the request.

    A new file in the workspace may be scratch, so it does not count here.
    """
    ended = [view for view in bases if view.status == "success"]
    if contract.files or not ended:
        return contract

    def made(view: RunView) -> bool:
        return any(rel.startswith("outputs/") or (seed_dir / rel).is_file() for rel in view.changed if rel not in view.deleted)

    return replace(contract, files=True, source="runs") if sum(made(view) for view in ended) * 2 > len(ended) else contract


def _empty(path: Path) -> bool:
    size = path.stat().st_size
    return size == 0 or (size <= 4096 and not path.read_bytes().strip())


def _broken(path: Path) -> str:
    """Why a file cannot be what its name says, or "". A type this does not know passes."""
    kind = path.suffix.lower()
    if path.stat().st_size > _MAX_PARSED:
        return ""
    try:
        if kind == ".json":
            json.loads(path.read_text(encoding="utf-8-sig"))
        elif kind in (".csv", ".tsv"):
            with path.open(encoding="utf-8-sig", newline="") as handle:
                sum(1 for _ in csv.reader(handle, delimiter="\t" if kind == ".tsv" else ","))
        elif kind in _OFFICE:
            with zipfile.ZipFile(path) as archive:
                if bad := archive.testzip():
                    return f"{bad} in it is damaged"
        elif kind == ".pdf" and not path.read_bytes()[:1024].lstrip().startswith(b"%PDF"):
            return "not a PDF"
    except (OSError, ValueError, csv.Error, zipfile.BadZipFile, RecursionError, NotImplementedError, RuntimeError) as exc:
        return f"{type(exc).__name__}: {exc}"[:200]
    return ""


def assess(view: RunView, files_dir: Path, seed_dir: Path, contract: Contract) -> None:
    """Set ``product``, ``problems`` and ``verified`` of one rollout from what it left."""
    problems: list[dict[str, str]] = []

    def problem(code: str, **more: str) -> None:
        problems.append({"code": code, **more})

    present = [rel for rel in view.changed if rel not in view.deleted and (files_dir / rel).is_file()]
    left = bool(view.changed) or bool(view.final_text.strip())
    verification = view.verification or {}
    if view.status != "success":
        problem(f"run_{view.status}", **({"detail": view.error[:300]} if view.error else {}))
    elif is_budget_stop(view.stop_reason):
        problem("stopped_early", detail=str(view.stop_reason))
    if left:
        for rel in contract.required:
            if rel not in present:
                # A named file that was there before and stays as it was is no work of this run.
                kept = rel not in view.changed and (seed_dir / rel).is_file()
                problem("unchanged_file" if kept else "missing_file", path=rel)
        if contract.files and not contract.required and not present:
            problem("no_file")
        if not contract.files and not view.changed and not view.final_text.strip():
            problem("no_answer")
        empty = {rel for rel in present if _empty(files_dir / rel)}
        for rel in present:
            # An empty file can be right next to others, such as a package marker.
            if rel in empty and (rel in contract.required or len(empty) == len(present)):
                problem("empty_file", path=rel)
            # A project's own .json can carry comments; one that is handed over has to parse.
            elif rel not in empty and (rel in contract.required or rel.startswith("outputs/")) and (why := _broken(files_dir / rel)):
                problem("broken_file", path=rel, detail=why)
        if verification.get("verdict") == "failed":
            problem("checks_failed", detail=", ".join(str(reason) for reason in verification.get("reasons") or []))
    view.problems = problems[:20]
    view.verified = left and verification.get("verdict") == "success"
    if not left:
        view.product = NONE
    elif not problems:
        view.product = VALID
    elif all(item["code"].startswith("run_") or item["code"] in _UNFINISHED for item in problems):
        view.product = PARTIAL
    else:
        view.product = INVALID


def describe(problems: Iterable[Mapping[str, str]]) -> str:
    """The problems in one line for a record, by code."""
    return "; ".join(item["code"] + (f" {item['path']}" if item.get("path") else "") + (f" ({item['detail']})" if item.get("detail") else "") for item in problems)


def fingerprint(view: RunView, files_dir: Path) -> str:
    """Equal for two results that put the same bytes at the same paths, or give the same words when there are no files."""
    digest = hashlib.sha256()
    if not view.changed:
        digest.update(" ".join(view.final_text.split()).encode())
    for rel in sorted(view.changed):
        path = files_dir / rel
        digest.update(f"{rel}\0{hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else 'deleted'}\n".encode())
    return digest.hexdigest()
