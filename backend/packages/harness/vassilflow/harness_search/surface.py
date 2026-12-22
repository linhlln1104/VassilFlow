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
# Modified for VassilFlow from harness2/core/tree.py: one fixed surface of two
# always-on files and on-demand skills. Scripts, subagents, plugins and hooks
# are not editable here, because a VassilFlow harness must never gain code or
# permissions from a proposal.

"""The editable harness tree: read, validate, write and diff.

A tree maps a relative path to its text. The edit contract is the reference
method's: files a proposal does not touch are inherited, a deleted file removes
that component, and a proposal that changes nothing is a valid KEEP_BASE.

The surface is deliberately narrower than the reference one. It holds
instructions only: ``scope.md`` (the kind of request the harness is for),
``guidance.md`` (procedure and standing rules), ``memory.md`` (short facts true
for every task here) and ``skills/<name>/SKILL.md`` (on-demand workflows).
Nothing on it can run code, call a tool or change what the agent is allowed to
do.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

Tree = dict[str, str]

ALWAYS_ON: tuple[str, ...] = ("guidance.md", "memory.md")
ALWAYS_ON_MAX = 6000
# The kind of request the harness is for. Entries approved before it existed have none.
SCOPE = "scope.md"
SCOPE_MAX = 400
SKILL_DIR = "skills"
SKILL_MAX = 16000
MAX_SKILLS = 8
OVERLAY_TAG = "harness_adaptation"

_NAME = r"[a-z0-9][a-z0-9_\-]*"
_SKILL = re.compile(rf"{SKILL_DIR}/({_NAME})/SKILL\.md")
# A component that closes or reopens the overlay tag could end the section the
# prompt wraps it in and pose as host instructions.
_TAG = re.compile(rf"<\s*/?\s*{OVERLAY_TAG}\b", re.IGNORECASE)

_PATH = re.compile(r"[\w./\-]+\.\w{1,8}\b")

TRIGGER_LINE = "When {desc}, read the `{name}` skill."


def normalize_rel(rel: str) -> str:
    """Normalise a relative path, rejecting escapes before it is joined to a directory."""
    r = str(rel).strip().replace("\\", "/")
    if r.startswith("/") or ".." in r.split("/") or ":" in r:
        raise ValueError(f"path escapes the harness: {rel!r}")
    while r.startswith("./"):
        r = r[2:]
    return r.strip("/")


def is_allowed(rel: str) -> bool:
    """Whether this path is on the editable surface. A predicate: it never raises."""
    try:
        rel = normalize_rel(rel)
    except ValueError:
        return False
    return rel == SCOPE or rel in ALWAYS_ON or bool(_SKILL.fullmatch(rel))


def skill_names(tree: Tree) -> list[str]:
    return sorted({m.group(1) for rel in tree if (m := _SKILL.fullmatch(rel))})


def skill_path(name: str) -> str:
    return f"{SKILL_DIR}/{name}/SKILL.md"


def read_tree(d: Path | str, *, rejected: list[str] | None = None) -> Tree:
    """rel -> content for every file on the editable surface.

    Pass ``rejected`` to collect paths that exist on disk but are off the surface.
    """
    d = Path(d)
    out: Tree = {}
    if not d.is_dir():
        return out
    for p in sorted(d.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        rel = p.relative_to(d).as_posix()
        if not is_allowed(rel):
            if rejected is not None:
                rejected.append(rel)
            continue
        out[rel] = p.read_text(encoding="utf-8", errors="replace")
    return out


def write_tree(tree: Tree, dest: Path | str) -> Path:
    """Materialise an exact editable tree with both always-on files present.

    Files outside the editable surface are preserved; editable files already there are not.
    """
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for p in sorted(dest.rglob("*"), reverse=True):
        if p.is_file() and is_allowed(p.relative_to(dest).as_posix()):
            p.unlink()
    for name in ALWAYS_ON:
        if name not in tree:
            (dest / name).write_text("", encoding="utf-8", newline="\n")
    for rel, content in tree.items():
        p = dest / normalize_rel(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8", newline="\n")
    return dest


def always_on_text(tree: Tree) -> str:
    return "\n\n".join(tree.get(a, "") for a in ALWAYS_ON).strip()


def scope_text(tree: Tree) -> str:
    """The scope as one line."""
    return " ".join(tree.get(SCOPE, "").split())


def files_named(tree: Tree, created: Iterable[str], existing: Iterable[str]) -> list[str]:
    """The ``created`` files the tree names, by full path or by the end of it.

    A name an ``existing`` file also answers to does not count: the harness may
    mean that one.
    """

    def endings(paths: Iterable[str]) -> dict[str, str]:
        return {"/".join(parts[i:]): path for path in paths for parts in [path.split("/")] for i in range(len(parts))}

    known = endings(existing)
    wanted = {name: path for name, path in endings(created).items() if name not in known}
    said = {token.strip("./") for text in tree.values() for token in _PATH.findall(text)}
    return sorted({wanted[name] for name in said & set(wanted)})


def skill_description(tree: Tree, name: str) -> str:
    fm = tree.get(skill_path(name), "")[:600]
    m = re.search(r"^description:\s*(.+)$", fm, re.M)
    return m.group(1).strip() if m else ""


def autotrigger(tree: Tree) -> list[str]:
    """Give every skill a trigger line in ``guidance.md``; return the names repaired.

    A line that would push the always-on text over its cap is skipped, and
    validation then reports the untriggered skill.
    """
    fixed: list[str] = []
    for name in skill_names(tree):
        if name in always_on_text(tree):
            continue
        desc = skill_description(tree, name).rstrip(".") or f"the {name} workflow applies"
        line = TRIGGER_LINE.format(name=name, desc=desc[0].lower() + desc[1:] if desc else desc)
        if len(always_on_text(tree)) + len(line) + 2 > ALWAYS_ON_MAX:
            continue
        cur = tree.get("guidance.md", "")
        tree["guidance.md"] = (cur.rstrip() + "\n" + line) if cur.strip() else line
        fixed.append(name)
    return fixed


def validate(tree: Tree) -> dict:
    """Raise ValueError listing every problem; return a census of the validated tree."""
    errs: list[str] = []
    for rel in tree:
        if not is_allowed(rel):
            errs.append(f"{rel} is off the editable surface")
    body = always_on_text(tree)
    if len(body) > ALWAYS_ON_MAX:
        errs.append(f"always-on text is {len(body)} chars, over the {ALWAYS_ON_MAX} cap; it is paid for on every model call, so move procedure into a skill")
    if len(scope_text(tree)) > SCOPE_MAX:
        errs.append(f"{SCOPE} is {len(scope_text(tree))} chars, over the {SCOPE_MAX} cap; name the kind of request in one or two sentences")
    skills = skill_names(tree)
    if len(skills) > MAX_SKILLS:
        errs.append(f"{len(skills)} skills, over the cap of {MAX_SKILLS}")
    for name in skills:
        src = tree[skill_path(name)]
        fm = src[:600]
        if len(src) > SKILL_MAX:
            errs.append(f"{skill_path(name)} is {len(src)} chars, over the {SKILL_MAX} cap")
        if not re.search(r"^description:\s*\S", fm, re.M):
            errs.append(f"{skill_path(name)} needs a `description:` line in its frontmatter")
        m_name = re.search(r"^name:\s*(\S+)\s*$", fm, re.M)
        if not (m_name and m_name.group(1) == name):
            errs.append(f"{skill_path(name)} needs frontmatter `name: {name}` matching its directory")
        if name not in body:
            errs.append(f"skill '{name}' is never named in guidance.md or memory.md, so the agent will not know to read it; add: " + TRIGGER_LINE.format(name=name, desc="<the situation>"))
    for rel, src in tree.items():
        if _TAG.search(src):
            errs.append(f"{rel} contains a `{OVERLAY_TAG}` tag, which the host reserves")
    if errs:
        raise ValueError(" | ".join(errs))
    return {"always_on_chars": len(body), "n_files": len(tree), "skills": len(skills)}


def diff_summary(before: Tree, after: Tree) -> dict:
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    modified = sorted(rel for rel in set(before) & set(after) if before[rel] != after[rel])
    return {"added": added, "removed": removed, "modified": modified, "always_on_char_delta": len(always_on_text(after)) - len(always_on_text(before))}


def is_unchanged(before: Tree, after: Tree) -> bool:
    """Whether the instructions are equal, treating an empty always-on file and a missing one alike.

    The scope alone is not an adaptation: it tells the agent nothing new.
    """

    def norm(tree: Tree) -> Tree:
        return {rel: text for rel, text in tree.items() if rel != SCOPE and not (rel in ALWAYS_ON and not text.strip())}

    return norm(before) == norm(after)


def diversity(trees: dict[str, Tree]) -> dict:
    """Pairwise line-Jaccard over candidate trees, so collapse to one body is visible."""
    names = sorted(trees)
    if len(names) < 2:
        return {"n": len(names), "n_distinct": len(names), "mean_line_jaccard": 1.0}

    def lines(t: Tree) -> set[str]:
        return {f"{rel}:{ln}" for rel, c in t.items() for ln in c.splitlines() if ln.strip()}

    sets = {n: lines(trees[n]) for n in names}
    sims = []
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            u = sets[a] | sets[b]
            sims.append(len(sets[a] & sets[b]) / len(u) if u else 1.0)
    distinct = len({tuple(sorted(t.items())) for t in trees.values()})
    return {"n": len(names), "n_distinct": distinct, "mean_line_jaccard": round(sum(sims) / len(sims), 4)}
