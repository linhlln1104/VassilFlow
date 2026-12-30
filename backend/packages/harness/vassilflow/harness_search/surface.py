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
# always-on files and on-demand skills, plus scripts, helper agents and hooks
# where the operator allows them. A plugin has no counterpart: it would be code
# in the Gateway, so a hook here only picks from actions that the host owns.

"""The editable harness tree: read, validate, write and diff.

A tree maps a relative path to its text. The edit contract is the reference
method's: files a proposal does not touch are inherited, a deleted file removes
that component, and a proposal that changes nothing is a valid KEEP_BASE.

The surface always holds instructions: ``guidance.md`` (procedure, standing
rules, tool use), ``memory.md`` (durable facts) and ``skills/<name>/SKILL.md``
(on-demand workflows). Three more kinds exist where the operator switched them
on, and a proposal that uses one elsewhere is rejected with that reason:

- ``scripts/<name>.py`` and ``skills/<name>/scripts/<file>.py`` run in the
  offline container only, on a copy of the run's files.
- ``agents/<name>/AGENT.md`` is a helper with file tools, at most those of the run.
- ``hooks.json`` picks host-owned reminders and checks (``hooks.py``).

None of them can add a tool, a permission or code to the Gateway.
"""

from __future__ import annotations

import ast
import difflib
import re
from collections.abc import Set
from pathlib import Path

from vassilflow.harness_search import hooks

Tree = dict[str, str]

ALWAYS_ON: tuple[str, ...] = ("guidance.md", "memory.md")
ALWAYS_ON_MAX = 6000
SKILL_DIR = "skills"
SKILL_MAX = 16000
MAX_SKILLS = 8
SCRIPTS = "scripts"
AGENTS = "agents"
HOOKS = "hooks"
# What an operator can add to the instructions; ``frozenset()`` is the default.
COMPONENTS: tuple[str, ...] = (SCRIPTS, AGENTS, HOOKS)
NO_COMPONENTS: frozenset[str] = frozenset()
SCRIPT_MAX = 32_000
MAX_SCRIPTS = 8
AGENT_MAX = 8_000
MAX_AGENTS = 4
HOOKS_FILE = "hooks.json"
# A helper agent gets these at most, and only those that its run has.
AGENT_TOOLS: tuple[str, ...] = ("ls", "read_file", "glob", "grep", "write_file", "str_replace")
OVERLAY_TAG = "harness_adaptation"

_NAME = r"[a-z0-9][a-z0-9_\-]*"
_SKILL = re.compile(rf"{SKILL_DIR}/({_NAME})/SKILL\.md")
_SCRIPT = re.compile(rf"(?:{SCRIPTS}|{SKILL_DIR}/{_NAME}/scripts)/{_NAME}\.py")
_AGENT = re.compile(rf"{AGENTS}/({_NAME})/AGENT\.md")
_SCRIPT_REF = re.compile(rf"(?<![\w./\-])((?:{SKILL_DIR}/{_NAME}/)?scripts/{_NAME}\.py)")
# A component that closes or reopens the overlay tag could end the section the
# prompt wraps it in and pose as host instructions.
_TAG = re.compile(rf"<\s*/?\s*{OVERLAY_TAG}\b", re.IGNORECASE)

TRIGGER_LINE = "When {desc}, read the `{name}` skill."


def normalize_rel(rel: str) -> str:
    """Normalise a relative path, rejecting escapes before it is joined to a directory."""
    r = str(rel).strip().replace("\\", "/")
    if r.startswith("/") or ".." in r.split("/") or ":" in r:
        raise ValueError(f"path escapes the harness: {rel!r}")
    while r.startswith("./"):
        r = r[2:]
    return r.strip("/")


def component_of(rel: str) -> str | None:
    """``instructions`` or a name of ``COMPONENTS``; None for a path that no harness has. It never raises."""
    try:
        rel = normalize_rel(rel)
    except ValueError:
        return None
    if rel in ALWAYS_ON or _SKILL.fullmatch(rel):
        return "instructions"
    if _SCRIPT.fullmatch(rel):
        return SCRIPTS
    if _AGENT.fullmatch(rel):
        return AGENTS
    return HOOKS if rel == HOOKS_FILE else None


def is_allowed(rel: str, components: Set[str] = NO_COMPONENTS) -> bool:
    """Whether this path is on the editable surface. A predicate: it never raises."""
    kind = component_of(rel)
    return kind == "instructions" or kind in components


def script_names(tree: Tree) -> list[str]:
    return sorted(rel for rel in tree if component_of(rel) == SCRIPTS)


def agent_names(tree: Tree) -> list[str]:
    return sorted({m.group(1) for rel in tree if (m := _AGENT.fullmatch(rel))})


def agent_path(name: str) -> str:
    return f"{AGENTS}/{name}/AGENT.md"


def _frontmatter(text: str) -> tuple[dict[str, str], str]:
    """The ``key: value`` lines of a leading ``---`` block, and the text after it."""
    match = re.match(r"\s*---\s*\n(.*?)\n---\s*(?:\n|$)(.*)", text, re.DOTALL)
    if match is None:
        return {}, text
    pairs = (line.partition(":") for line in match.group(1).splitlines() if ":" in line)
    return {key.strip(): value.strip().strip("\"'") for key, _, value in pairs}, match.group(2)


def agent_spec(tree: Tree, name: str) -> dict:
    """``description``, ``tools`` and ``instructions`` of a helper; without ``tools:`` it only reads."""
    head, body = _frontmatter(tree[agent_path(name)])
    named = [tool.strip().strip("\"'") for tool in head.get("tools", "").strip("[]").split(",") if tool.strip()]
    return {"name": name, "description": head.get("description", ""), "tools": named or ["ls", "read_file", "glob", "grep"], "instructions": body.strip()}


def skill_names(tree: Tree) -> list[str]:
    return sorted({m.group(1) for rel in tree if (m := _SKILL.fullmatch(rel))})


def skill_path(name: str) -> str:
    return f"{SKILL_DIR}/{name}/SKILL.md"


def read_tree(d: Path | str, *, rejected: list[str] | None = None, components: Set[str] = NO_COMPONENTS) -> Tree:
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
        if not is_allowed(rel, components):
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
        if p.is_file() and component_of(p.relative_to(dest).as_posix()):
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


def _extra_problems(tree: Tree, body: str) -> list[str]:
    errs: list[str] = []
    scripts = script_names(tree)
    if len(scripts) > MAX_SCRIPTS:
        errs.append(f"{len(scripts)} scripts, over the cap of {MAX_SCRIPTS}")
    text = "\n".join(src for rel, src in tree.items() if component_of(rel) != SCRIPTS)
    for rel in scripts:
        if len(tree[rel]) > SCRIPT_MAX:
            errs.append(f"{rel} is {len(tree[rel])} chars, over the {SCRIPT_MAX} cap")
        try:
            ast.parse(tree[rel], filename=rel)
        except (SyntaxError, ValueError) as exc:
            errs.append(f"{rel} does not parse: {exc}"[:300])
        if rel not in text:
            errs.append(f"{rel} is never named, so nothing will run it; name that path in guidance.md, in a skill or in {HOOKS_FILE}")
    for rel in sorted(set(_SCRIPT_REF.findall(text)) - set(scripts)):
        errs.append(f"{rel} is named but not part of the harness; add the file or remove the reference")
    agents = agent_names(tree)
    if len(agents) > MAX_AGENTS:
        errs.append(f"{len(agents)} helper agents, over the cap of {MAX_AGENTS}")
    for name in agents:
        path, spec = agent_path(name), agent_spec(tree, name)
        if len(tree[path]) > AGENT_MAX:
            errs.append(f"{path} is {len(tree[path])} chars, over the {AGENT_MAX} cap")
        if not spec["description"] or not spec["instructions"]:
            errs.append(f"{path} needs a `description:` line in its frontmatter and instructions after it")
        if unknown := sorted(set(spec["tools"]) - set(AGENT_TOOLS)):
            errs.append(f"{path} asks for {', '.join(unknown)}; a helper can have {', '.join(AGENT_TOOLS)}")
        if name not in body:
            errs.append(f"helper '{name}' is never named in guidance.md or memory.md, so the agent will not call it")
    if HOOKS_FILE in tree:
        try:
            named = {rule.script for rule in hooks.parse(tree[HOOKS_FILE]).before_finish if rule.script}
        except hooks.HookError as exc:
            errs.append(f"{HOOKS_FILE}: {exc}")
        else:
            errs += [f"{HOOKS_FILE} runs {rel}, which is not part of the harness" for rel in sorted(named - set(scripts))]
    return errs


def validate(tree: Tree, components: Set[str] = NO_COMPONENTS) -> dict:
    """Raise ValueError listing every problem; return a census of the validated tree."""
    errs: list[str] = []
    for rel in tree:
        if not is_allowed(rel, components):
            kind = component_of(rel)
            errs.append(f"{rel} is off the editable surface" + (f": this deployment does not allow {kind} in a harness" if kind else ""))
    body = always_on_text(tree)
    if len(body) > ALWAYS_ON_MAX:
        errs.append(f"always-on text is {len(body)} chars, over the {ALWAYS_ON_MAX} cap; it is paid for on every model call, so move procedure into a skill")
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
    errs += _extra_problems(tree, body)
    for rel, src in tree.items():
        if _TAG.search(src):
            errs.append(f"{rel} contains a `{OVERLAY_TAG}` tag, which the host reserves")
    if errs:
        raise ValueError(" | ".join(errs))
    return {"always_on_chars": len(body), "n_files": len(tree), "skills": len(skills), "scripts": len(script_names(tree)), "agents": len(agent_names(tree)), "hooks": int(HOOKS_FILE in tree)}


def diff_summary(before: Tree, after: Tree) -> dict:
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    modified = sorted(rel for rel in set(before) & set(after) if before[rel] != after[rel])
    return {"added": added, "removed": removed, "modified": modified, "always_on_char_delta": len(always_on_text(after)) - len(always_on_text(before))}


def unified(before: Tree, after: Tree, *, label: str) -> str:
    """A complete diff of two harnesses, for the composer and the reflection."""
    lines: list[str] = []
    for rel in sorted(before.keys() | after.keys()):
        lines += difflib.unified_diff(before.get(rel, "").splitlines(keepends=True), after.get(rel, "").splitlines(keepends=True), f"current/{rel}", f"{label}/{rel}")
    return "".join(lines)


def is_unchanged(before: Tree, after: Tree) -> bool:
    """Whether the instructions are equal, treating an empty always-on file and a missing one alike."""

    def norm(tree: Tree) -> Tree:
        return {rel: text for rel, text in tree.items() if text.strip() or rel not in ALWAYS_ON}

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
