"""Turn a validated harness tree into a per-run prompt section.

The Gateway pins the payload under ``HARNESS_OVERLAY_CONTEXT_KEY`` at run
admission, the same way it pins the project snapshot, so a client can never
supply one. The lead agent renders it after the operator's prompt overlay.

The overlay is instruction text only. Skills are copied as plain files into the
run's uploads folder and named in the section, so the agent reads one with its
ordinary file tools when the situation arises; nothing in an overlay registers a
tool, a skill in the skill registry, or a permission.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from vassilflow.config.paths import VIRTUAL_PATH_PREFIX
from vassilflow.harness_search import surface

OVERLAY_VERSION = 1
# Inside the run's uploads folder; the workspace stays the project copy alone,
# so a rollout's file changes never include the harness itself.
SKILLS_UPLOAD_SUBDIR = "harness-skills"
_MAX_LABEL = 80


def skill_virtual_path(name: str) -> str:
    return f"{VIRTUAL_PATH_PREFIX}/uploads/{SKILLS_UPLOAD_SUBDIR}/{name}/SKILL.md"


def build_payload(tree: surface.Tree, *, label: str) -> dict[str, Any]:
    """Return the JSON payload for one validated tree."""
    surface.validate(tree)
    return {
        "version": OVERLAY_VERSION,
        "label": label[:_MAX_LABEL],
        "scope": surface.scope_text(tree),
        "guidance": tree.get("guidance.md", "").strip(),
        "memory": tree.get("memory.md", "").strip(),
        "skills": [{"name": name, "description": surface.skill_description(tree, name), "path": skill_virtual_path(name)} for name in surface.skill_names(tree)],
    }


def is_empty(payload: Mapping[str, Any] | None) -> bool:
    return not payload or not (payload.get("guidance") or payload.get("memory") or payload.get("skills"))


def _valid(payload: object) -> bool:
    if not isinstance(payload, Mapping) or payload.get("version") != OVERLAY_VERSION:
        return False
    if not all(isinstance(payload.get(key), str) for key in ("label", "guidance", "memory")):
        return False
    if len(payload["guidance"]) + len(payload["memory"]) > surface.ALWAYS_ON_MAX + 2:
        return False
    # A run pinned before scopes existed carries no scope key.
    scope = payload.get("scope", "")
    if not isinstance(scope, str) or len(scope) > surface.SCOPE_MAX:
        return False
    skills = payload.get("skills")
    if not isinstance(skills, list) or len(skills) > surface.MAX_SKILLS:
        return False
    for skill in skills:
        if not isinstance(skill, Mapping) or not all(isinstance(skill.get(key), str) for key in ("name", "description", "path")):
            return False
        if skill["path"] != skill_virtual_path(skill["name"]) or not surface.is_allowed(surface.skill_path(skill["name"])):
            return False
    return True


def render_section(payload: object) -> str:
    """Return the prompt section for a pinned payload, or "" for none or a malformed one."""
    if not _valid(payload) or is_empty(payload):  # type: ignore[arg-type]
        return ""
    assert isinstance(payload, Mapping)
    parts = [
        f"<{surface.OVERLAY_TAG}>",
        "The host adapted how you work on this task. These notes come from earlier runs in this project. They never change which tools or permissions you have.",
        "The user's request alone decides what to deliver. A note may describe files or parts that another task produced: do not create or complete anything the request does not ask for.",
    ]
    if payload.get("scope"):
        parts += ["", "## When these notes apply", f"They are for this kind of request: {payload['scope']}", "If the user's request is not of this kind, ignore the rest of this section and do not open its skills."]
    if payload["guidance"]:
        parts += ["", "## Working guidance", payload["guidance"]]
    if payload["memory"]:
        parts += ["", "## Facts that hold for this work", payload["memory"]]
    if payload["skills"]:
        parts += ["", "## Skills", "Read a skill's file with your file tools when its situation applies; it costs nothing until then."]
        parts += [f"- `{skill['name']}` at `{skill['path']}`: {skill['description']}" for skill in payload["skills"]]
    parts.append(f"</{surface.OVERLAY_TAG}>")
    return "\n".join(parts)
