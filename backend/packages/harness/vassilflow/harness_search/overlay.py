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

from collections.abc import Mapping, Set
from typing import Any

from vassilflow.config.paths import VIRTUAL_PATH_PREFIX
from vassilflow.harness_search import surface

OVERLAY_VERSION = 1
# Inside the run's uploads folder; the workspace stays the project copy alone,
# so a rollout's file changes never include the harness itself.
SKILLS_UPLOAD_SUBDIR = "harness-skills"
SCRIPTS_UPLOAD_SUBDIR = "harness-scripts"
_MAX_LABEL = 80


def skill_virtual_path(name: str) -> str:
    return f"{VIRTUAL_PATH_PREFIX}/uploads/{SKILLS_UPLOAD_SUBDIR}/{name}/SKILL.md"


def script_upload_path(rel: str) -> str:
    """Where a script of the harness lies below the run's uploads: with its skill, or in a folder of its own."""
    if rel.startswith(f"{surface.SKILL_DIR}/"):
        return f"{SKILLS_UPLOAD_SUBDIR}/{rel.removeprefix(f'{surface.SKILL_DIR}/')}"
    return f"{SCRIPTS_UPLOAD_SUBDIR}/{rel.removeprefix(f'{surface.SCRIPTS}/')}"


def script_virtual_path(rel: str) -> str:
    return f"{VIRTUAL_PATH_PREFIX}/uploads/{script_upload_path(rel)}"


def build_payload(tree: surface.Tree, *, label: str, components: Set[str] = surface.NO_COMPONENTS) -> dict[str, Any]:
    """Return the JSON payload for one validated tree. ``components`` are those that the deployment allows."""
    surface.validate(tree, components)
    extra: dict[str, Any] = {}
    if surface.SCRIPTS in components:
        # Every rollout of such an experiment can run code, with a harness or without one.
        extra["run_code"] = True
        extra["scripts"] = [{"name": rel, "path": script_virtual_path(rel)} for rel in surface.script_names(tree)]
    if agents := [surface.agent_spec(tree, name) for name in surface.agent_names(tree)]:
        extra["agents"] = agents
    if surface.HOOKS_FILE in tree:
        extra["hooks"] = tree[surface.HOOKS_FILE]
    return {
        **extra,
        "version": OVERLAY_VERSION,
        "label": label[:_MAX_LABEL],
        "guidance": tree.get("guidance.md", "").strip(),
        "memory": tree.get("memory.md", "").strip(),
        "skills": [{"name": name, "description": surface.skill_description(tree, name), "path": skill_virtual_path(name)} for name in surface.skill_names(tree)],
    }


def is_empty(payload: Mapping[str, Any] | None) -> bool:
    return not payload or not any(payload.get(key) for key in ("guidance", "memory", "skills", "scripts", "agents"))


def _valid(payload: object) -> bool:
    if not isinstance(payload, Mapping) or payload.get("version") != OVERLAY_VERSION:
        return False
    if not all(isinstance(payload.get(key), str) for key in ("label", "guidance", "memory")):
        return False
    if len(payload["guidance"]) + len(payload["memory"]) > surface.ALWAYS_ON_MAX + 2:
        return False
    skills = payload.get("skills")
    if not isinstance(skills, list) or len(skills) > surface.MAX_SKILLS:
        return False
    for skill in skills:
        if not isinstance(skill, Mapping) or not all(isinstance(skill.get(key), str) for key in ("name", "description", "path")):
            return False
        if skill["path"] != skill_virtual_path(skill["name"]) or not surface.is_allowed(surface.skill_path(skill["name"])):
            return False
    scripts, agents = payload.get("scripts", []), payload.get("agents", [])
    if not isinstance(scripts, list) or not isinstance(agents, list) or len(scripts) > surface.MAX_SCRIPTS or len(agents) > surface.MAX_AGENTS:
        return False
    for script in scripts:
        if not isinstance(script, Mapping) or surface.component_of(str(script.get("name"))) != surface.SCRIPTS or script.get("path") != script_virtual_path(script["name"]):
            return False
    return all(_valid_agent(agent) for agent in agents)


def _valid_agent(agent: object) -> bool:
    if not isinstance(agent, Mapping) or not all(isinstance(agent.get(key), str) for key in ("name", "description", "instructions")):
        return False
    tools = agent.get("tools")
    return surface.component_of(surface.agent_path(agent["name"])) == surface.AGENTS and isinstance(tools, list) and set(tools) <= set(surface.AGENT_TOOLS)


def harness_agents(payload: object) -> dict[str, dict[str, Any]]:
    """The helper agents of a pinned payload by name; none when anything in it is malformed."""
    if not _valid(payload):
        return {}
    assert isinstance(payload, Mapping)
    return {agent["name"]: dict(agent) for agent in payload.get("agents", [])}


def runs_code(payload: object) -> bool:
    """Whether the host offers this run the offline script runner."""
    return isinstance(payload, Mapping) and payload.get("run_code") is True


def render_section(payload: object) -> str:
    """Return the prompt section for a pinned payload, or "" for none or a malformed one."""
    if not _valid(payload) or is_empty(payload):  # type: ignore[arg-type]
        return ""
    assert isinstance(payload, Mapping)
    parts = [
        f"<{surface.OVERLAY_TAG}>",
        "The host adapted how you work on this task. These notes come from earlier runs of this request on a copy of the files; your files are as they were before those runs.",
        "The notes never change which tools or permissions you have, and the user's request alone decides what to deliver.",
    ]
    if payload["guidance"]:
        parts += ["", "## Working guidance", payload["guidance"]]
    if payload["memory"]:
        parts += ["", "## Facts that hold for this work", payload["memory"]]
    if payload["skills"]:
        parts += ["", "## Skills", "Read a skill's file with your file tools when its situation applies; it costs nothing until then."]
        parts += [f"- `{skill['name']}` at `{skill['path']}`: {skill['description']}" for skill in payload["skills"]]
    if payload.get("scripts"):
        parts += ["", "## Scripts", "Run one with `run_python` at the path given here. It works on a copy of your files, offline."]
        parts += [f"- `{script['name']}` at `{script['path']}`" for script in payload["scripts"]]
    if payload.get("agents"):
        parts += ["", "## Helpers", "Call one with `task` and its name as `subagent_type`. It sees only what you write in the call."]
        parts += [f"- `{agent['name']}`: {agent['description']}" for agent in payload["agents"]]
    parts.append(f"</{surface.OVERLAY_TAG}>")
    return "\n".join(parts)
