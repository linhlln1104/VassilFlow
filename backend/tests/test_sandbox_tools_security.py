import asyncio
import io
import json
import os
import threading
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from vassilflow.sandbox.exceptions import SandboxError
from vassilflow.sandbox.local.local_sandbox import LocalSandbox
from vassilflow.sandbox.tools import (
    VIRTUAL_PATH_PREFIX,
    _compiled_mask_patterns,
    _drop_disabled_skill_paths,
    _extract_skill_name_from_skills_path,
    _get_custom_mount_for_path,
    _get_custom_mounts,
    _is_acp_workspace_path,
    _is_custom_mount_path,
    _is_skills_path,
    _mask_source_roots,
    _reject_path_traversal,
    _resolve_acp_workspace_path,
    _resolve_and_validate_user_data_path,
    _resolve_skills_path,
    bash_tool,
    ls_tool,
    mask_local_paths_in_output,
    replace_virtual_path,
    replace_virtual_paths_in_command,
    str_replace_tool,
    validate_local_bash_command_paths,
    validate_local_tool_path,
    write_file_tool,
)

_THREAD_DATA = {
    "workspace_path": "/tmp/vassilflow/threads/t1/user-data/workspace",
    "uploads_path": "/tmp/vassilflow/threads/t1/user-data/uploads",
    "outputs_path": "/tmp/vassilflow/threads/t1/user-data/outputs",
}


# ---------- replace_virtual_path ----------


def test_replace_virtual_path_maps_virtual_root_and_subpaths() -> None:
    assert Path(replace_virtual_path("/mnt/user-data/workspace/a.txt", _THREAD_DATA)).as_posix() == "/tmp/vassilflow/threads/t1/user-data/workspace/a.txt"
    assert Path(replace_virtual_path("/mnt/user-data", _THREAD_DATA)).as_posix() == "/tmp/vassilflow/threads/t1/user-data"


def test_replace_virtual_path_preserves_trailing_slash() -> None:
    """Trailing slash must survive virtual-to-actual path replacement.

    Regression: '/mnt/user-data/workspace/' was previously returned without
    the trailing slash, causing string concatenations like
    output_dir + 'file.txt' to produce a missing-separator path.
    """
    result = replace_virtual_path("/mnt/user-data/workspace/", _THREAD_DATA)
    assert result.endswith("/"), f"Expected trailing slash, got: {result!r}"
    assert result == "/tmp/vassilflow/threads/t1/user-data/workspace/"


def test_replace_virtual_path_preserves_trailing_slash_windows_style() -> None:
    """Trailing slash must be preserved as backslash when actual_base is Windows-style.

    If actual_base uses backslash separators, appending '/' would produce a
    mixed-separator path.  The separator must match the style of actual_base.
    """
    win_thread_data = {
        "workspace_path": r"C:\vassilflow\threads\t1\user-data\workspace",
        "uploads_path": r"C:\vassilflow\threads\t1\user-data\uploads",
        "outputs_path": r"C:\vassilflow\threads\t1\user-data\outputs",
    }
    result = replace_virtual_path("/mnt/user-data/workspace/", win_thread_data)
    assert result.endswith("\\"), f"Expected trailing backslash for Windows path, got: {result!r}"
    assert "/" not in result, f"Mixed separators in Windows path: {result!r}"


def test_replace_virtual_path_preserves_windows_style_for_nested_subdir_trailing_slash() -> None:
    """Nested Windows-style subdirectories must keep backslashes throughout."""
    win_thread_data = {
        "workspace_path": r"C:\vassilflow\threads\t1\user-data\workspace",
        "uploads_path": r"C:\vassilflow\threads\t1\user-data\uploads",
        "outputs_path": r"C:\vassilflow\threads\t1\user-data\outputs",
    }
    result = replace_virtual_path("/mnt/user-data/workspace/subdir/", win_thread_data)
    assert result == "C:\\vassilflow\\threads\\t1\\user-data\\workspace\\subdir\\"
    assert "/" not in result, f"Mixed separators in Windows path: {result!r}"


def test_replace_virtual_paths_in_command_preserves_trailing_slash() -> None:
    """Trailing slash on a virtual path inside a command must be preserved."""
    cmd = """python -c "output_dir = '/mnt/user-data/workspace/'; print(output_dir + 'some_file.txt')\""""
    result = replace_virtual_paths_in_command(cmd, _THREAD_DATA)
    assert "/tmp/vassilflow/threads/t1/user-data/workspace/" in result, f"Trailing slash lost in: {result!r}"


# ---------- mask_local_paths_in_output ----------


def test_mask_local_paths_in_output_hides_host_paths() -> None:
    output = "Created: /tmp/vassilflow/threads/t1/user-data/workspace/result.txt"
    masked = mask_local_paths_in_output(output, _THREAD_DATA)

    assert "/tmp/vassilflow/threads/t1/user-data" not in masked
    assert "/mnt/user-data/workspace/result.txt" in masked


def test_mask_local_paths_in_output_hides_skills_host_paths() -> None:
    """Skills host paths in bash output should be masked to virtual paths."""
    with (
        patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
        patch("vassilflow.sandbox.tools._get_skills_host_path", return_value="/home/user/vassilflow/skills"),
    ):
        output = "Reading: /home/user/vassilflow/skills/public/bootstrap/SKILL.md"
        masked = mask_local_paths_in_output(output, _THREAD_DATA)

        assert "/home/user/vassilflow/skills" not in masked
        assert "/mnt/skills/public/bootstrap/SKILL.md" in masked


@pytest.mark.parametrize("suffix", ["-extra/data.txt", "2/x", ".bak", "foo", "_backup/y"])
def test_mask_local_paths_does_not_match_inside_longer_sibling(suffix: str) -> None:
    """A host base must not match inside a sibling that merely shares its prefix.

    The trailing group needs a separator to consume anything, so without a
    segment-boundary lookahead the regex matches the bare base and
    ``replace_match`` takes its ``matched_path == base`` branch -- rewriting
    ``.../skills-extra/data.txt`` to ``/mnt/skills-extra/data.txt``, a container
    path forward resolution refuses to map back. Reverse-direction mirror of
    ``LocalSandbox._reverse_output_patterns`` (#4035).
    """
    with (
        patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
        patch("vassilflow.sandbox.tools._get_skills_host_path", return_value="/home/user/vassilflow/skills"),
    ):
        output = f"found /home/user/vassilflow/skills{suffix}"
        masked = mask_local_paths_in_output(output, None)

        assert masked == output
        assert "/mnt/skills" not in masked


@pytest.mark.parametrize("suffix", ["-backup/hello.py", "2/hello.py", ".old", "_tmp/x"])
def test_mask_local_paths_does_not_match_inside_longer_acp_sibling(suffix: str) -> None:
    """Same bug, second source: the ACP workspace has no enclosing virtual root.

    ``_compiled_mask_patterns`` builds every source's matcher, so the ACP
    workspace carried the same defect as skills -- and unlike user-data (see
    below) nothing maps its parent, so ``/mnt/acp-workspace-backup/hello.py``
    is unresolvable in both directions.
    """
    acp_host = "/home/user/.vassilflow/acp-workspace"
    with patch("vassilflow.sandbox.tools._get_acp_workspace_host_path", return_value=acp_host):
        output = f"copied {acp_host}{suffix}"
        masked = mask_local_paths_in_output(output, _THREAD_DATA)

        assert masked == output
        assert "/mnt/acp-workspace" not in masked


@pytest.mark.parametrize("suffix", ["2/report.txt", ".bak/report.txt", "-old"])
def test_mask_local_paths_user_data_sibling_is_carried_by_the_virtual_root(suffix: str) -> None:
    """User-data siblings are benign -- and must stay that way.

    ``_thread_virtual_to_actual_mappings`` also maps the virtual root
    ``/mnt/user-data`` to the three dirs' common parent, so a sibling of
    ``outputs`` is still *inside* a mount and has a real virtual path. Whichever
    pattern wins -- the bare ``outputs`` base (pre-#4053) or the root (post-) --
    the string is the same, so the boundary changes nothing here.

    Green on ``main`` too: this is not a bug anchor, it guards the boundary from
    being narrowed into one that would stop translating a mapped path.
    """
    masked = mask_local_paths_in_output(f"wrote /tmp/vassilflow/threads/t1/user-data/outputs{suffix}", _THREAD_DATA)

    assert masked == f"wrote /mnt/user-data/outputs{suffix}"
    assert replace_virtual_path(f"/mnt/user-data/outputs{suffix}", _THREAD_DATA) == f"/tmp/vassilflow/threads/t1/user-data/outputs{suffix}"


@pytest.mark.parametrize(
    ("boundary", "expected"),
    [
        (", done", "/mnt/skills, done"),
        (":/other", "/mnt/skills:/other"),
        (" tail", "/mnt/skills tail"),
        ('"quoted', '/mnt/skills"quoted'),
        # A backslash is consumed by the trailing group (Windows paths match in
        # full, separator normalised) rather than acting as a terminator -- but
        # it must still reach the trailing group, which needs the lookahead to
        # admit it first.
        ("\\win", "/mnt/skills/win"),
    ],
)
def test_mask_local_paths_still_matches_base_before_non_slash_boundaries(boundary: str, expected: str) -> None:
    """The lookahead must not narrow away boundaries that translate today.

    This runs over arbitrary command output, where a base can legitimately be
    followed by a comma (prose), a colon (PATH-style concatenation) or a
    backslash (Windows separator). Borrowing the shell-oriented class from
    ``_command_pattern`` -- ``(?=/|$|[\\s"';&|<>()])`` -- admits none of the
    three, so the lookahead would fail and the raw host path would be emitted.
    """
    with (
        patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
        patch("vassilflow.sandbox.tools._get_skills_host_path", return_value="/home/user/vassilflow/skills"),
    ):
        masked = mask_local_paths_in_output(f"root is /home/user/vassilflow/skills{boundary}", None)

        assert masked == f"root is {expected}"
        assert "/home/user/vassilflow/skills" not in masked


# Every redundant masking pass -- separator variants, the realpath spelling, the
# ``/mnt/user-data`` root mapping, ``LocalSandbox``'s own reverse resolution --
# happened to recover one swallowed entry, which hid the leak for short lists.
# The lists below outnumber those passes on every platform.
_PATH_LIST_ENTRIES = 8


def test_mask_local_paths_masks_every_entry_of_a_colon_joined_path_list() -> None:
    """Both source kinds: skills use the compiled regex, user-data the scanner."""
    skills = "/home/user/vassilflow/skills"
    workspace = _THREAD_DATA["workspace_path"]
    hosts = [f"{skills}/s{i}/bin" for i in range(_PATH_LIST_ENTRIES)] + [f"{workspace}/w{i}/bin" for i in range(_PATH_LIST_ENTRIES)]
    virtuals = [f"/mnt/skills/s{i}/bin" for i in range(_PATH_LIST_ENTRIES)] + [f"/mnt/user-data/workspace/w{i}/bin" for i in range(_PATH_LIST_ENTRIES)]

    with (
        patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
        patch("vassilflow.sandbox.tools._get_skills_host_path", return_value=skills),
    ):
        masked = mask_local_paths_in_output("PATH=" + ":".join([*hosts, "/usr/bin"]), _THREAD_DATA)

    assert masked == "PATH=" + ":".join([*virtuals, "/usr/bin"])


@pytest.mark.parametrize("prefix", ["", "cwd: ", "see "])
def test_mask_local_paths_translates_a_bare_base_at_end_of_output(prefix: str) -> None:
    """``$`` is load-bearing: output ending exactly at a host base still masks.

    Without it the lookahead fails and the raw host path is handed to the model
    -- the leak this function exists to prevent.
    """
    with (
        patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
        patch("vassilflow.sandbox.tools._get_skills_host_path", return_value="/home/user/vassilflow/skills"),
    ):
        masked = mask_local_paths_in_output(f"{prefix}/home/user/vassilflow/skills", None)

        assert masked == f"{prefix}/mnt/skills"
        assert "/home/user/vassilflow/skills" not in masked


def test_mask_local_paths_compiled_patterns_are_cached() -> None:
    """The compiled patterns for a given source set are built once and reused
    (mask runs once per glob/grep match, so this avoids per-match recompiles)."""
    sources = (("/tmp/vassilflow/threads/t1/user-data/workspace", "/mnt/user-data/workspace"),)
    first = _compiled_mask_patterns(sources)
    second = _compiled_mask_patterns(sources)
    assert first is second  # cache hit -> identical object, not rebuilt


def test_mask_local_paths_cache_does_not_retain_per_thread_sources() -> None:
    """Unique thread paths must not become process-lifetime regex-cache keys."""
    _compiled_mask_patterns.cache_clear()

    with (
        patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
        patch("vassilflow.sandbox.tools._get_skills_host_path", return_value="/srv/vassilflow/skills"),
        patch("vassilflow.sandbox.tools._get_acp_workspace_host_path", return_value=None),
    ):
        for index in range(32):
            root = f"/tmp/vassilflow/threads/thread-{index}/user-data"
            thread_data = {
                "workspace_path": f"{root}/workspace",
                "uploads_path": f"{root}/uploads",
                "outputs_path": f"{root}/outputs",
            }
            masked = mask_local_paths_in_output(f"created {root}/workspace/result.txt", thread_data)
            assert masked == "created /mnt/user-data/workspace/result.txt"

    cache_info = _compiled_mask_patterns.cache_info()
    assert cache_info.currsize == 1
    assert cache_info.misses == 1


def test_mask_local_paths_caches_dynamic_source_resolution_per_root() -> None:
    """A batched glob/grep must not repeat ``realpath`` for every match."""
    _compiled_mask_patterns.cache_clear()
    _mask_source_roots.cache_clear()

    try:
        with (
            patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
            patch("vassilflow.sandbox.tools._get_skills_host_path", return_value="/srv/vassilflow/skills"),
            patch("vassilflow.sandbox.tools._get_acp_workspace_host_path", return_value=None),
            patch("vassilflow.config.paths.get_paths", side_effect=RuntimeError("skip user paths")),
            patch("vassilflow.sandbox.tools.os.path.realpath", side_effect=lambda path: path) as realpath,
        ):
            for _ in range(200):
                masked = mask_local_paths_in_output("created /tmp/vassilflow/threads/t1/user-data/workspace/result.txt", _THREAD_DATA)
                assert masked == "created /mnt/user-data/workspace/result.txt"

        # One stable skills root plus the workspace/uploads/outputs/thread roots.
        assert realpath.call_count == 5
        assert _mask_source_roots.cache_info().maxsize == 256
    finally:
        _compiled_mask_patterns.cache_clear()
        _mask_source_roots.cache_clear()


def test_mask_local_paths_stable_across_repeated_and_batched_calls() -> None:
    """Masking is identical whether applied once or repeatedly (per-match path)."""
    output = "a /tmp/vassilflow/threads/t1/user-data/workspace/x.txt and /tmp/vassilflow/threads/t1/user-data/outputs/y.log"
    once = mask_local_paths_in_output(output, _THREAD_DATA)
    twice = mask_local_paths_in_output(once, _THREAD_DATA)
    assert "/tmp/vassilflow/threads/t1/user-data" not in once
    assert "/mnt/user-data/workspace/x.txt" in once
    assert "/mnt/user-data/outputs/y.log" in once
    # Re-masking already-masked output leaves it unchanged (no host paths left).
    assert twice == once
    # Mapping outputs one-by-one matches masking each independently.
    assert [mask_local_paths_in_output(o, _THREAD_DATA) for o in (output, output)] == [once, once]


def test_mask_local_paths_no_thread_data_still_masks_skills() -> None:
    """With thread_data=None, skills host paths are still masked (user-data skipped)."""
    with (
        patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
        patch("vassilflow.sandbox.tools._get_skills_host_path", return_value="/home/user/vassilflow/skills"),
    ):
        masked = mask_local_paths_in_output("Reading: /home/user/vassilflow/skills/a/b.md", None)
        assert "/home/user/vassilflow/skills" not in masked
        assert "/mnt/skills/a/b.md" in masked


def test_mask_local_paths_normalizes_windows_spelled_skill_tails() -> None:
    """The static-pattern splice normalizes nested Windows-spelled tails.

    This is the Linux-CI guard for the ``mask_local_paths_in_output`` splice:
    the host root and the output are Windows-spelled *strings*, so the tail
    keeps backslashes on every platform. Reverting the normalization here
    turns this test red on Linux CI too, not only on Windows hosts.
    """
    windows_root = "C:\\Users\\alice\\vassilflow\\skills"
    with (
        patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
        patch("vassilflow.sandbox.tools._get_skills_host_path", return_value=windows_root),
    ):
        masked = mask_local_paths_in_output(f"Reading: {windows_root}\\lark-cli\\lark-doc\\SKILL.md", None)

    assert masked == "Reading: /mnt/skills/lark-cli/lark-doc/SKILL.md"


def test_mask_local_paths_hides_global_integration_skill_paths(tmp_path: Path) -> None:
    from vassilflow.config.paths import Paths

    paths = Paths(base_dir=tmp_path)
    integration_dir = tmp_path / "integrations" / "skills" / "lark-cli" / "lark-doc"
    integration_dir.mkdir(parents=True)
    output = f"Reading: {integration_dir / 'SKILL.md'}"

    with (
        patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
        patch("vassilflow.sandbox.tools._get_skills_host_path", return_value="/home/user/vassilflow/skills"),
        patch("vassilflow.config.paths.get_paths", return_value=paths),
        patch("vassilflow.runtime.user_context.get_effective_user_id", return_value="alice"),
    ):
        masked = mask_local_paths_in_output(output, _THREAD_DATA)

    assert str(integration_dir) not in masked
    assert "/mnt/skills/integrations/lark-cli/lark-doc/SKILL.md" in masked


# ---------- _reject_path_traversal ----------


def test_reject_path_traversal_blocks_dotdot() -> None:
    with pytest.raises(PermissionError, match="path traversal"):
        _reject_path_traversal("/mnt/user-data/workspace/../../etc/passwd")


def test_reject_path_traversal_blocks_dotdot_at_start() -> None:
    with pytest.raises(PermissionError, match="path traversal"):
        _reject_path_traversal("../etc/passwd")


def test_reject_path_traversal_blocks_backslash_dotdot() -> None:
    with pytest.raises(PermissionError, match="path traversal"):
        _reject_path_traversal("/mnt/user-data/workspace\\..\\..\\etc\\passwd")


def test_reject_path_traversal_allows_normal_paths() -> None:
    # Should not raise
    _reject_path_traversal("/mnt/user-data/workspace/file.txt")
    _reject_path_traversal("/mnt/skills/public/bootstrap/SKILL.md")
    _reject_path_traversal("/mnt/user-data/workspace/sub/dir/file.py")


def test_reject_path_traversal_allows_windows_reserved_names() -> None:
    """Reserved names are a portability concern, not directory traversal."""
    for path in (
        "/mnt/user-data/workspace/CON",
        "/mnt/user-data/workspace/dir/COM1.txt",
        "/mnt/user-data/workspace/file.txt.",
        "/mnt/user-data/workspace/file.txt ",
    ):
        _reject_path_traversal(path)


def test_reject_path_traversal_allows_names_that_only_look_reserved() -> None:
    _reject_path_traversal("/mnt/user-data/workspace/contour.txt")


# ---------- validate_local_tool_path ----------


def test_validate_local_tool_path_rejects_non_virtual_path() -> None:
    with pytest.raises(PermissionError, match="Only paths under"):
        validate_local_tool_path("/Users/someone/config.yaml", _THREAD_DATA)


def test_validate_local_tool_path_rejects_non_virtual_path_mentions_configured_mounts() -> None:
    with pytest.raises(PermissionError, match="configured mount paths"):
        validate_local_tool_path("/Users/someone/config.yaml", _THREAD_DATA)


def test_validate_local_tool_path_prioritizes_user_data_before_custom_mounts() -> None:
    from vassilflow.config.sandbox_config import VolumeMountConfig

    mounts = [
        VolumeMountConfig(host_path="/tmp/host-user-data", container_path=VIRTUAL_PATH_PREFIX, read_only=False),
    ]
    with patch("vassilflow.sandbox.tools._get_custom_mounts", return_value=mounts):
        validate_local_tool_path(f"{VIRTUAL_PATH_PREFIX}/workspace/file.txt", _THREAD_DATA, read_only=True)

    with patch("vassilflow.sandbox.tools._get_custom_mounts", return_value=mounts):
        with pytest.raises(PermissionError, match="path traversal"):
            validate_local_tool_path(f"{VIRTUAL_PATH_PREFIX}/workspace/../../etc/passwd", _THREAD_DATA, read_only=True)


def test_volume_mount_config_normalizes_trailing_slashes() -> None:
    """The provider strips trailing slashes when building mappings; the config must too.

    Otherwise a natural ``container_path: /mnt/reports/`` spelling works at the
    sandbox layer while every tool's path gate compares against the raw value
    and rejects the mount with a confusing PermissionError.
    """
    from vassilflow.config.sandbox_config import VolumeMountConfig

    assert VolumeMountConfig(host_path="/tmp/host", container_path="/mnt/reports/").container_path == "/mnt/reports"
    assert VolumeMountConfig(host_path="/tmp/host", container_path="/mnt/reports//").container_path == "/mnt/reports"
    assert VolumeMountConfig(host_path="/tmp/host", container_path="/mnt/reports").container_path == "/mnt/reports"


@pytest.mark.parametrize("raw", ["/", "//", "///", ""])
def test_volume_mount_config_rejects_the_container_root(raw: str) -> None:
    """The container root and a blank value cannot be expressed in the path gates, so reject them at load.

    On ``main`` an empty ``container_path`` made the gates match every absolute
    path (``path == "" or path.startswith("/")``), letting one mount's
    ``read_only`` flag silently apply to all paths.
    """
    from pydantic import ValidationError

    from vassilflow.config.sandbox_config import VolumeMountConfig

    with pytest.raises(ValidationError, match="container_path"):
        VolumeMountConfig(host_path="/tmp/host", container_path=raw)


def test_skills_config_normalizes_trailing_slashes() -> None:
    """skills.container_path feeds the same as-is prefix comparison in _is_skills_path."""
    from vassilflow.config.skills_config import SkillsConfig

    assert SkillsConfig(container_path="/mnt/skills/").container_path == "/mnt/skills"
    assert SkillsConfig(container_path="/mnt/skills//").container_path == "/mnt/skills"
    assert SkillsConfig().container_path == "/mnt/skills"


@pytest.mark.parametrize("raw", ["/", "//", ""])
def test_skills_config_rejects_the_container_root(raw: str) -> None:
    from pydantic import ValidationError

    from vassilflow.config.skills_config import SkillsConfig

    with pytest.raises(ValidationError, match="container_path"):
        SkillsConfig(container_path=raw)


def test_is_skills_path_accepts_prefix_declared_with_trailing_slash() -> None:
    """A skills prefix configured as ``/mnt/skills/`` must keep gating skills paths."""
    from vassilflow.config.skills_config import SkillsConfig

    prefix = SkillsConfig(container_path="/mnt/skills/").container_path
    with patch("vassilflow.sandbox.tools._get_skills_container_path", return_value=prefix):
        assert _is_skills_path("/mnt/skills/reporter/SKILL.md")
        assert not _is_skills_path("/mnt/skillsmalformed/SKILL.md")


def test_validate_local_tool_path_accepts_mount_declared_with_trailing_slash() -> None:
    """A mount configured as ``/mnt/reports/`` must keep working for reads and writes."""
    from vassilflow.config.sandbox_config import VolumeMountConfig

    mounts = [VolumeMountConfig(host_path="/tmp/host-reports", container_path="/mnt/reports/", read_only=False)]
    with patch("vassilflow.sandbox.tools._get_custom_mounts", return_value=mounts):
        validate_local_tool_path("/mnt/reports/notes.txt", _THREAD_DATA, read_only=True)
        validate_local_tool_path("/mnt/reports/notes.txt", _THREAD_DATA, read_only=False)


def test_validate_local_tool_path_honors_read_only_mount_declared_with_trailing_slash() -> None:
    from vassilflow.config.sandbox_config import VolumeMountConfig

    mounts = [VolumeMountConfig(host_path="/tmp/host-reports", container_path="/mnt/reports/", read_only=True)]
    with patch("vassilflow.sandbox.tools._get_custom_mounts", return_value=mounts):
        validate_local_tool_path("/mnt/reports/notes.txt", _THREAD_DATA, read_only=True)
        with pytest.raises(PermissionError, match="read-only mount"):
            validate_local_tool_path("/mnt/reports/notes.txt", _THREAD_DATA, read_only=False)


def test_validate_local_tool_path_rejects_bare_virtual_root() -> None:
    """The bare /mnt/user-data root without trailing slash is not a valid sub-path."""
    with pytest.raises(PermissionError, match="Only paths under"):
        validate_local_tool_path(VIRTUAL_PATH_PREFIX, _THREAD_DATA)


def test_validate_local_tool_path_allows_bare_virtual_root_for_reads() -> None:
    """The local provider maps the aggregate root so it can be listed like AIO."""
    validate_local_tool_path(VIRTUAL_PATH_PREFIX, _THREAD_DATA, read_only=True)


@pytest.mark.parametrize("path", [VIRTUAL_PATH_PREFIX, f"{VIRTUAL_PATH_PREFIX}/", f"{VIRTUAL_PATH_PREFIX}/stray.txt"])
def test_resolve_user_data_path_keeps_rejecting_the_root(path: str) -> None:
    """Read and search tools resolve here; only ls lists the root, one allowed dir at a time."""
    with pytest.raises(PermissionError, match="path traversal"):
        _resolve_and_validate_user_data_path(path, _THREAD_DATA)


def test_ls_tool_rejects_user_data_root_without_a_shared_parent(tmp_path) -> None:
    """Without a common parent there is no host root to list, so stay closed."""
    thread_data = {name: str(tmp_path / name / name.removesuffix("_path")) for name in ("workspace_path", "uploads_path", "outputs_path")}
    for directory in thread_data.values():
        Path(directory).mkdir(parents=True)
    runtime = SimpleNamespace(state={"sandbox": {"sandbox_id": "local"}, "thread_data": thread_data}, context={"thread_id": "thread-1"})

    with patch("vassilflow.sandbox.tools.ensure_sandbox_initialized", return_value=LocalSandbox(id="local")):
        result = ls_tool.func(runtime=runtime, description="list", path=VIRTUAL_PATH_PREFIX)

    assert result == f"Error: Permission denied: {VIRTUAL_PATH_PREFIX}"


@pytest.mark.parametrize("path", [VIRTUAL_PATH_PREFIX, f"{VIRTUAL_PATH_PREFIX}/"])
def test_write_file_tool_rejects_user_data_root(tmp_path, path: str) -> None:
    thread_data = {name: str(tmp_path / "user-data" / name.removesuffix("_path")) for name in ("workspace_path", "uploads_path", "outputs_path")}
    for directory in thread_data.values():
        Path(directory).mkdir(parents=True)
    runtime = SimpleNamespace(state={"sandbox": {"sandbox_id": "local"}, "thread_data": thread_data}, context={"thread_id": "thread-1"})
    sandbox = SimpleNamespace(write_file=lambda *args, **kwargs: pytest.fail("write reached the sandbox"))

    with patch("vassilflow.sandbox.tools.ensure_sandbox_initialized", return_value=sandbox):
        result = write_file_tool.func(runtime=runtime, description="write", path=path, content="x")

    assert result == f"Error: Permission denied writing to file: {path}"


def test_validate_local_tool_path_allows_user_data_paths() -> None:
    # Should not raise — user-data paths are always allowed
    validate_local_tool_path(f"{VIRTUAL_PATH_PREFIX}/workspace/file.txt", _THREAD_DATA)
    validate_local_tool_path(f"{VIRTUAL_PATH_PREFIX}/uploads/doc.pdf", _THREAD_DATA)
    validate_local_tool_path(f"{VIRTUAL_PATH_PREFIX}/outputs/result.csv", _THREAD_DATA)


def test_validate_local_tool_path_allows_user_data_write() -> None:
    # read_only=False (default) should still work for user-data paths
    validate_local_tool_path(f"{VIRTUAL_PATH_PREFIX}/workspace/file.txt", _THREAD_DATA, read_only=False)


def test_validate_local_tool_path_read_allows_nonportable_names() -> None:
    """Reads must not fail solely because the name is not Windows-portable."""
    validate_local_tool_path(f"{VIRTUAL_PATH_PREFIX}/uploads/aux.pdf", _THREAD_DATA, read_only=True)
    validate_local_tool_path(f"{VIRTUAL_PATH_PREFIX}/uploads/notes.txt ", _THREAD_DATA, read_only=True)
    validate_local_tool_path(f"{VIRTUAL_PATH_PREFIX}/uploads/contour.txt", _THREAD_DATA, read_only=True)


def test_validate_local_tool_path_write_rejects_new_nonportable_names() -> None:
    with pytest.raises(PermissionError, match="Access denied"):
        validate_local_tool_path(f"{VIRTUAL_PATH_PREFIX}/uploads/aux.pdf", _THREAD_DATA, read_only=False)
    with pytest.raises(PermissionError, match="Access denied"):
        validate_local_tool_path(f"{VIRTUAL_PATH_PREFIX}/uploads/notes.txt ", _THREAD_DATA, read_only=False)
    with pytest.raises(PermissionError, match="path traversal"):
        validate_local_tool_path(f"{VIRTUAL_PATH_PREFIX}/uploads/../../etc/passwd", _THREAD_DATA, read_only=False)


@pytest.mark.parametrize("name", ["COM¹", "com².txt", "COM³.log", "LPT¹", "lpt².md", "LPT³.pdf"])
def test_validate_local_tool_path_rejects_new_superscript_device_names(name: str) -> None:
    path = f"{VIRTUAL_PATH_PREFIX}/workspace/{name}"
    with pytest.raises(PermissionError, match="Access denied"):
        validate_local_tool_path(path, _THREAD_DATA, read_only=False)
    validate_local_tool_path(path, _THREAD_DATA, read_only=True)


@pytest.mark.parametrize("name", ["CONIN$", "conout$", "CONIN$.txt", "CONOUT$.log"])
def test_validate_local_tool_path_rejects_new_console_device_names(name: str) -> None:
    path = f"{VIRTUAL_PATH_PREFIX}/workspace/{name}"
    with pytest.raises(PermissionError, match="Access denied"):
        validate_local_tool_path(path, _THREAD_DATA, read_only=False)
    validate_local_tool_path(path, _THREAD_DATA, read_only=True)


@pytest.mark.parametrize("name", ["NUL .txt", "con  .log", "COM1 .txt", "lpt²  .md", "CONIN$ .txt", "conout$  .log"])
def test_validate_local_tool_path_rejects_new_padded_device_names(name: str) -> None:
    path = f"{VIRTUAL_PATH_PREFIX}/workspace/{name}"
    with pytest.raises(PermissionError, match="Access denied"):
        validate_local_tool_path(path, _THREAD_DATA, read_only=False)
    validate_local_tool_path(path, _THREAD_DATA, read_only=True)


def test_validate_local_tool_path_rejects_traversal_in_user_data() -> None:
    """Path traversal via .. in user-data paths must be rejected."""
    with pytest.raises(PermissionError, match="path traversal"):
        validate_local_tool_path(f"{VIRTUAL_PATH_PREFIX}/workspace/../../etc/passwd", _THREAD_DATA)


def test_validate_local_tool_path_rejects_traversal_in_skills() -> None:
    """Path traversal via .. in skills paths must be rejected."""
    with patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"):
        with pytest.raises(PermissionError, match="path traversal"):
            validate_local_tool_path("/mnt/skills/../../etc/passwd", _THREAD_DATA, read_only=True)


def test_validate_local_tool_path_rejects_none_thread_data() -> None:
    """Missing thread_data should raise SandboxRuntimeError."""
    from vassilflow.sandbox.exceptions import SandboxRuntimeError

    with pytest.raises(SandboxRuntimeError):
        validate_local_tool_path(f"{VIRTUAL_PATH_PREFIX}/workspace/file.txt", None)


# ---------- _resolve_skills_path ----------


def test_resolve_skills_path_resolves_correctly() -> None:
    """Skills virtual path should resolve to host path."""
    with (
        patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
        patch("vassilflow.sandbox.tools._get_skills_host_path", return_value="/home/user/vassilflow/skills"),
    ):
        resolved = _resolve_skills_path("/mnt/skills/public/bootstrap/SKILL.md")
        assert resolved == "/home/user/vassilflow/skills/public/bootstrap/SKILL.md"


def test_resolve_skills_path_resolves_root() -> None:
    """Skills container root should resolve to host skills directory."""
    with (
        patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
        patch("vassilflow.sandbox.tools._get_skills_host_path", return_value="/home/user/vassilflow/skills"),
    ):
        resolved = _resolve_skills_path("/mnt/skills")
        assert resolved == "/home/user/vassilflow/skills"


def test_extract_skill_name_from_integration_skill_path() -> None:
    with patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"):
        assert _extract_skill_name_from_skills_path("/mnt/skills/integrations/lark-cli/lark-doc/SKILL.md") == "lark-doc"
        assert _extract_skill_name_from_skills_path("/mnt/skills/integrations/lark-cli") is None


def test_drop_disabled_skill_paths_keys_equivalent_spellings_by_normalized_category() -> None:
    """Equivalent spellings of the same skills tree must not fold a public and a
    custom skill with the same name into one cached verdict."""
    looked_up: list[str] = []

    def is_disabled(path: str, *, user_id: str | None = None) -> bool:
        looked_up.append(path)
        return "/custom/" in path

    public = "/mnt//skills/public/dup/SKILL.md"
    custom = "/mnt//skills/custom/dup/SKILL.md"
    with (
        patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
        patch("vassilflow.sandbox.tools._is_disabled_skill_path", side_effect=is_disabled),
    ):
        kept = _drop_disabled_skill_paths([public, custom])

    assert kept == [public]
    # Both categories were looked up: sharing the verdict would leave the
    # disabled custom skill's file in the result.
    assert len(looked_up) == 2


def test_resolve_skills_path_resolves_global_integration_skills(tmp_path: Path) -> None:
    from vassilflow.config.paths import Paths

    paths = Paths(base_dir=tmp_path)
    expected = tmp_path / "integrations" / "skills" / "lark-cli" / "lark-doc" / "SKILL.md"
    with (
        patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
        patch("vassilflow.sandbox.tools._get_skills_host_path", return_value="/home/user/vassilflow/skills"),
        patch("vassilflow.config.paths.get_paths", return_value=paths),
        patch("vassilflow.runtime.user_context.get_effective_user_id", return_value="alice"),
    ):
        resolved = _resolve_skills_path("/mnt/skills/integrations/lark-cli/lark-doc/SKILL.md")

    assert resolved == str(expected)


def test_resolve_skills_path_blocks_integration_traversal(tmp_path: Path) -> None:
    from vassilflow.config.paths import Paths

    paths = Paths(base_dir=tmp_path)
    with (
        patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
        patch("vassilflow.sandbox.tools._get_skills_host_path", return_value="/home/user/vassilflow/skills"),
        patch("vassilflow.config.paths.get_paths", return_value=paths),
        patch("vassilflow.runtime.user_context.get_effective_user_id", return_value="alice"),
    ):
        with pytest.raises(PermissionError, match="path traversal detected"):
            _resolve_skills_path("/mnt/skills/integrations/../../etc/passwd")


def test_resolve_skills_path_raises_when_not_configured() -> None:
    """Should raise FileNotFoundError when skills directory is not available."""
    with (
        patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
        patch("vassilflow.sandbox.tools._get_skills_host_path", return_value=None),
    ):
        with pytest.raises(FileNotFoundError, match="Skills directory not available"):
            _resolve_skills_path("/mnt/skills/public/bootstrap/SKILL.md")


# ---------- _resolve_and_validate_user_data_path ----------


def test_resolve_and_validate_user_data_path_resolves_correctly(tmp_path: Path) -> None:
    """Resolved path should land inside the correct thread directory."""
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    thread_data = {
        "workspace_path": str(workspace),
        "uploads_path": str(tmp_path / "uploads"),
        "outputs_path": str(tmp_path / "outputs"),
    }
    resolved = _resolve_and_validate_user_data_path("/mnt/user-data/workspace/hello.txt", thread_data)
    assert resolved == str(workspace / "hello.txt")


def test_resolve_and_validate_user_data_path_blocks_traversal(tmp_path: Path) -> None:
    """Even after resolution, path must stay within allowed roots."""
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    thread_data = {
        "workspace_path": str(workspace),
        "uploads_path": str(tmp_path / "uploads"),
        "outputs_path": str(tmp_path / "outputs"),
    }
    # This path resolves outside the allowed roots
    with pytest.raises(PermissionError):
        _resolve_and_validate_user_data_path("/mnt/user-data/workspace/../../../etc/passwd", thread_data)


# ---------- replace_virtual_paths_in_command ----------


def test_replace_virtual_paths_in_command_does_not_replace_skills_paths() -> None:
    """Skills virtual paths in commands should NOT be resolved by replace_virtual_paths_in_command.

    Skills and ACP workspace paths are resolved by the sandbox's
    PathMapping at execution time, not by pre-resolving in
    replace_virtual_paths_in_command, because the sandbox's user_id
    (from acquire time) may differ from the contextvar user_id used by
    _resolve_skills_path / _resolve_acp_workspace_path.
    """
    with (
        patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
        patch("vassilflow.sandbox.tools._get_skills_host_path", return_value="/home/user/vassilflow/skills"),
    ):
        cmd = "cat /mnt/skills/public/bootstrap/SKILL.md"
        result = replace_virtual_paths_in_command(cmd, _THREAD_DATA)
        # Skills paths should remain as virtual paths (not resolved)
        assert "/mnt/skills/public/bootstrap/SKILL.md" in result
        assert "/home/user/vassilflow/skills" not in result


def test_replace_virtual_paths_in_command_replaces_user_data_only() -> None:
    """Only user-data paths should be replaced; skills and ACP paths stay virtual."""
    with (
        patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"),
        patch("vassilflow.sandbox.tools._get_skills_host_path", return_value="/home/user/skills"),
    ):
        cmd = "cat /mnt/skills/public/SKILL.md > /mnt/user-data/workspace/out.txt"
        result = replace_virtual_paths_in_command(cmd, _THREAD_DATA)
        # Skills paths should remain virtual
        assert "/mnt/skills/public/SKILL.md" in result
        assert "/home/user/skills" not in result
        # User-data paths should still be resolved
        assert "/mnt/user-data" not in result
        assert "/tmp/vassilflow/threads/t1/user-data/workspace/out.txt" in result


@pytest.mark.parametrize(
    "sibling",
    [
        "/mnt/user-data-backup/secret.txt",
        "/mnt/user-data2/report.txt",
        "/mnt/user-data.bak",
        "/mnt/user-data_old/x",
    ],
)
def test_replace_virtual_paths_in_command_does_not_rewrite_prefix_siblings(sibling: str) -> None:
    """A path that merely starts with the virtual root is not a virtual path.

    The matcher's trailing group needs a ``/`` to consume anything, so when the
    character after ``/mnt/user-data`` is ``-``, ``.``, ``_``, a digit or a
    letter, the group matches empty and the bare root still matches. The
    substitution then rewrites it to the thread's host directory, and the rest of
    the sibling name rides along — handing the command a real host path outside
    the mount contract (``.../user-data-backup``), which the agent then reads or
    writes.

    Same defect as #4035 (reverse patterns) and #4053 (masking patterns),
    mirrored into the virtual→host command direction.
    """
    result = replace_virtual_paths_in_command(f"cat {sibling}", _THREAD_DATA)

    assert result == f"cat {sibling}"
    assert "/tmp/vassilflow/threads/t1" not in result


@pytest.mark.parametrize(
    "embedded",
    [
        "http://localhost:2026/api/threads/abc/artifacts/mnt/user-data/outputs/report.html",
        "https://example.com/mnt/user-data/outputs/a.txt",
        "backup/mnt/user-data/outputs/a.txt",
        "./mnt/user-data/outputs/a.txt",
    ],
)
def test_replace_virtual_paths_in_command_does_not_rewrite_embedded_roots(embedded: str) -> None:
    """The left-hand mirror of the prefix-sibling rule above.

    ``/mnt/user-data`` inside a longer path or URL — notably VassilFlow's own
    artifact URLs — is not a virtual path. Rewriting it splices the thread's host
    directory into the URL, so the request misses and leaks the host layout.
    """
    result = replace_virtual_paths_in_command(f"curl -s {embedded}", _THREAD_DATA)

    assert result == f"curl -s {embedded}"
    assert "/tmp/vassilflow/threads/t1" not in result


def test_replace_virtual_paths_in_command_still_rewrites_roots_that_start_a_path() -> None:
    result = replace_virtual_paths_in_command("cat file:///mnt/user-data/outputs/a.txt --out=/mnt/user-data/outputs/b.txt", _THREAD_DATA)

    assert "/mnt/user-data" not in result
    assert result.count("/tmp/vassilflow/threads/t1/user-data/outputs/") == 2


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        # The bare root, at end of string and before shell/text punctuation, must
        # keep translating — these guard the boundary from being narrowed too far.
        ("ls /mnt/user-data", "ls /tmp/vassilflow/threads/t1/user-data"),
        ("ls /mnt/user-data && pwd", "ls /tmp/vassilflow/threads/t1/user-data && pwd"),
        ("PYTHONPATH=/mnt/user-data:/opt x", "PYTHONPATH=/tmp/vassilflow/threads/t1/user-data:/opt x"),
        ("echo '/mnt/user-data, done'", "echo '/tmp/vassilflow/threads/t1/user-data, done'"),
        # Real children still translate.
        ("cat /mnt/user-data/workspace/a.txt", "cat /tmp/vassilflow/threads/t1/user-data/workspace/a.txt"),
    ],
)
def test_replace_virtual_paths_in_command_still_translates_genuine_paths(command: str, expected: str) -> None:
    """The narrowing must not stop translating paths that translate today."""
    assert replace_virtual_paths_in_command(command, _THREAD_DATA) == expected


# ---------- validate_local_bash_command_paths ----------


def test_validate_local_bash_command_paths_blocks_host_paths() -> None:
    with pytest.raises(PermissionError, match="Unsafe absolute paths"):
        validate_local_bash_command_paths("cat /etc/passwd", _THREAD_DATA)


@pytest.mark.parametrize("command", ["cat /etc/os-release", "curl file:///etc/os-release"])
def test_validate_local_bash_command_paths_guides_environment_probe_recovery(command: str) -> None:
    with pytest.raises(PermissionError) as exc_info:
        validate_local_bash_command_paths(command, _THREAD_DATA)

    message = str(exc_info.value)
    assert "For environment questions, use command-only probes" in message
    assert "otherwise use an allowed virtual path" in message
    assert "Do not repeat the rejected path" in message


def test_validate_local_bash_command_paths_allows_https_urls() -> None:
    """URLs like https://github.com/... must not be flagged as unsafe absolute paths."""
    validate_local_bash_command_paths(
        "cd /mnt/user-data/workspace && git clone https://github.com/CherryHQ/cherry-studio.git",
        _THREAD_DATA,
    )


def test_validate_local_bash_command_paths_allows_http_urls() -> None:
    """HTTP URLs must not be flagged as unsafe absolute paths."""
    validate_local_bash_command_paths(
        "curl http://example.com/file.tar.gz -o /mnt/user-data/workspace/file.tar.gz",
        _THREAD_DATA,
    )


def test_validate_local_bash_command_paths_allows_virtual_and_system_paths() -> None:
    validate_local_bash_command_paths(
        "/bin/echo ok > /mnt/user-data/workspace/out.txt && cat /dev/null",
        _THREAD_DATA,
    )


def test_validate_local_bash_command_paths_blocks_traversal_in_user_data() -> None:
    """Bash commands with traversal in user-data paths should be blocked."""
    with pytest.raises(PermissionError, match="path traversal"):
        validate_local_bash_command_paths(
            "cat /mnt/user-data/workspace/../../etc/passwd",
            _THREAD_DATA,
        )


def test_validate_local_bash_command_paths_blocks_traversal_in_skills() -> None:
    """Bash commands with traversal in skills paths should be blocked."""
    with patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"):
        with pytest.raises(PermissionError, match="path traversal"):
            validate_local_bash_command_paths(
                "cat /mnt/skills/../../etc/passwd",
                _THREAD_DATA,
            )


@pytest.mark.parametrize(
    "command",
    [
        "cat ../uploads/secret.txt",
        "cat subdir/../../secret.txt",
        "python script.py --input=../secret.txt",
        "echo ok > ../outputs/result.txt",
    ],
)
def test_validate_local_bash_command_paths_blocks_relative_dotdot_segments(command: str) -> None:
    with pytest.raises(PermissionError, match="path traversal"):
        validate_local_bash_command_paths(command, _THREAD_DATA)


def test_validate_local_bash_command_paths_blocks_cd_root_escape() -> None:
    with pytest.raises(PermissionError, match="Unsafe working directory"):
        validate_local_bash_command_paths("cd / && cat etc/passwd", _THREAD_DATA)


def test_validate_local_bash_command_paths_blocks_cd_parent_escape() -> None:
    with pytest.raises(PermissionError, match="path traversal"):
        validate_local_bash_command_paths("cd .. && cat etc/passwd", _THREAD_DATA)


def test_validate_local_bash_command_paths_blocks_cd_env_var_escape() -> None:
    with pytest.raises(PermissionError, match="Unsafe working directory"):
        validate_local_bash_command_paths("cd $HOME && cat .ssh/id_rsa", _THREAD_DATA)


def test_validate_local_bash_command_paths_blocks_multiline_cd_escape() -> None:
    with pytest.raises(PermissionError, match="Unsafe working directory"):
        validate_local_bash_command_paths("echo ok\ncd $HOME && cat .ssh/id_rsa", _THREAD_DATA)


@pytest.mark.parametrize(
    "command",
    [
        "command cd / && cat etc/passwd",
        "builtin cd $HOME && cat .ssh/id_rsa",
        "if cd $HOME; then cat .ssh/id_rsa; fi",
        "{ cd /; cat etc/passwd; }",
        'echo "$(cd $HOME && cat .ssh/id_rsa)"',
    ],
)
def test_validate_local_bash_command_paths_blocks_complex_cd_escapes(command: str) -> None:
    with pytest.raises(PermissionError, match="Unsafe working directory"):
        validate_local_bash_command_paths(command, _THREAD_DATA)


@pytest.mark.parametrize(
    "command",
    [
        "ls /",
        "ln -s / root && cat root/etc/passwd",
        "command ls /",
    ],
)
def test_validate_local_bash_command_paths_blocks_bare_root_path(command: str) -> None:
    with pytest.raises(PermissionError, match="Unsafe absolute paths"):
        validate_local_bash_command_paths(command, _THREAD_DATA)


@pytest.mark.parametrize(
    "command",
    [
        "echo cd /",
        "printf '%s\\n' pushd /",
    ],
)
def test_validate_local_bash_command_paths_allows_cd_words_as_arguments(command: str) -> None:
    validate_local_bash_command_paths(command, _THREAD_DATA)


def test_validate_local_bash_command_paths_allows_workspace_relative_paths() -> None:
    validate_local_bash_command_paths(
        "mkdir -p reports && python script.py data/input.csv > reports/out.txt",
        _THREAD_DATA,
    )


def test_validate_local_bash_command_paths_allows_cd_virtual_workspace_with_relative_paths() -> None:
    validate_local_bash_command_paths(
        "cd /mnt/user-data/workspace && cat data/input.csv > reports/out.txt",
        _THREAD_DATA,
    )


def test_validate_local_bash_command_paths_allows_http_url_dotdot_segments() -> None:
    validate_local_bash_command_paths(
        "curl https://example.com/packages/../archive.tar.gz -o /mnt/user-data/workspace/archive.tar.gz",
        _THREAD_DATA,
    )
    validate_local_bash_command_paths(
        "curl http://example.com/packages/../archive.tar.gz -o /mnt/user-data/workspace/archive.tar.gz",
        _THREAD_DATA,
    )


@pytest.mark.parametrize(
    "command",
    [
        # f-string / string-literal fragments with CJK text or template braces are
        # NOT path arguments and must not be flagged as unsafe absolute paths.
        "python3 -c \"print(f'/端口{port}')\"",
        "echo '健康检查 /端口 状态'",
        "python3 -c \"x = f'/{port}'\"",
        "python3 -c \"print('/devices/{id}/port')\"",
    ],
)
def test_validate_local_bash_command_paths_allows_non_path_string_literals(command: str) -> None:
    validate_local_bash_command_paths(command, _THREAD_DATA)


def test_validate_local_bash_command_paths_still_blocks_ascii_host_path_in_code() -> None:
    """The literal exemption is shape-based (non-ASCII / identifier-template
    braces); a plain ASCII host path stays blocked even when written inside a
    code string, so the guard keeps nudging the model toward virtual paths."""
    with pytest.raises(PermissionError, match="Unsafe absolute paths"):
        validate_local_bash_command_paths("python3 -c \"open('/etc/passwd').read()\"", _THREAD_DATA)


def test_validate_local_bash_command_paths_allows_quoted_paths_with_spaces() -> None:
    """Spaces inside quotes belong to the filename; they must not truncate a segment."""
    validate_local_bash_command_paths('cat "/mnt/user-data/uploads/report. final.txt"', _THREAD_DATA)
    validate_local_bash_command_paths('cat "/mnt/user-data/uploads/CON notes.txt"', _THREAD_DATA)


def _windows_extended(path: Path) -> str:
    return (chr(92) * 2) + "?" + chr(92) + str(path)


def _write_literal_host_file(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        fd = os.open(_windows_extended(path), os.O_CREAT | os.O_WRONLY | getattr(os, "O_BINARY", 0))
        try:
            os.write(fd, data)
        finally:
            os.close(fd)
    else:
        path.write_bytes(data)


def _remove_literal_host_file(path: Path) -> None:
    if os.name == "nt":
        raw = _windows_extended(path)
        if os.path.lexists(raw):
            os.remove(raw)
            return
    if path.exists():
        path.unlink()


def test_validate_local_bash_command_paths_allows_stored_nonportable_names(tmp_path: Path) -> None:
    """cat/mv of a host file that already exists is not blocked for its name."""
    uploads = tmp_path / "uploads"
    workspace = tmp_path / "workspace"
    outputs = tmp_path / "outputs"
    for directory in (uploads, workspace, outputs):
        directory.mkdir()
    reserved = uploads / "aux.pdf"
    spaced = uploads / "notes.txt "
    _write_literal_host_file(reserved, b"pdf")
    _write_literal_host_file(spaced, b"sp")
    thread = {
        "workspace_path": str(workspace),
        "uploads_path": str(uploads),
        "outputs_path": str(outputs),
    }
    try:
        validate_local_bash_command_paths('cat "/mnt/user-data/uploads/aux.pdf"', thread)
        validate_local_bash_command_paths('mv "/mnt/user-data/uploads/aux.pdf" /mnt/user-data/workspace/renamed.pdf', thread)
        validate_local_bash_command_paths('cat "/mnt/user-data/uploads/notes.txt "', thread)
        validate_local_tool_path("/mnt/user-data/uploads/aux.pdf", thread, read_only=False)
        validate_local_tool_path("/mnt/user-data/uploads/notes.txt ", thread, read_only=True)
    finally:
        _remove_literal_host_file(reserved)
        _remove_literal_host_file(spaced)


@pytest.mark.parametrize(
    "command",
    [
        'cat "/mnt/user-data/uploads/CON"',
        'cat "/mnt/user-data/uploads/report."',
        'cat "/mnt/user-data/uploads/foo bar/../../etc/passwd"',
        "cat /mnt/user-data/uploads/report. final.txt",
    ],
)
def test_validate_local_bash_command_paths_rejects_quoted_reserved_or_trailing_dot_paths(command: str) -> None:
    with pytest.raises(PermissionError):
        validate_local_bash_command_paths(command, _THREAD_DATA)


@pytest.mark.parametrize(
    "command",
    [
        # Bash brace expansion reconstitutes plain host paths at runtime
        # (`cat /etc/{passwd,shadow}` -> `cat /etc/passwd /etc/shadow`), so the
        # brace exemption must NOT fire on these — only single identifier-like
        # template placeholders such as `/devices/{id}/port` are text.
        "cat /etc/{passwd,shadow}",
        "cat /etc/passwd{,.bak}",
        "cat /{etc,var}/passwd",
        'bash -c "cat /etc/{passwd,shadow}"',
        # ``${VAR}`` shell variable expansion is the same bypass class: bash
        # substitutes a real host path at runtime even though `USER` is
        # identifier-shaped, so it must stay blocked too.
        "cat /home/${USER}/.ssh/id_rsa",
    ],
)
def test_validate_local_bash_command_paths_blocks_brace_expansion_host_paths(command: str) -> None:
    """Regression for the brace-expansion bypass: a `{...}` block that is not a
    single identifier placeholder (commas, dots, leading separators) must keep
    the host path blocked rather than be exempted as a literal."""
    with pytest.raises(PermissionError, match="Unsafe absolute paths"):
        validate_local_bash_command_paths(command, _THREAD_DATA)


@pytest.mark.parametrize(
    ("command", "rejected"),
    [
        # The absolute-path regex skips a ``/`` right after a word character,
        # so ``$HOME/...`` slipped through while ``~/``, ``${HOME}/`` and
        # ``"$HOME"/`` were rejected. All four expand to the same host path.
        ("cat $HOME/.ssh/id_rsa", "$HOME/.ssh/id_rsa"),
        ('cat "$HOME/.ssh/id_rsa"', "$HOME/.ssh/id_rsa"),
        ("ls $HOME/", "$HOME/"),
        ("cp /mnt/user-data/workspace/rc $HOME/.bashrc", "$HOME/.bashrc"),
        ("ls $VASSILFLOW_HOME/users", "$VASSILFLOW_HOME/users"),
        ("echo ok && cat $_cfg/x", "$_cfg/x"),
        # ``cd`` leaves OLDPWD at the Gateway's own working directory.
        ("cat $OLDPWD/config.yaml", "$OLDPWD/config.yaml"),
        # ``$PWD`` is the workspace only while the command does not rebind it.
        ("PWD=/; cat $PWD/etc/passwd", "$PWD/etc/passwd"),
        ("read PWD; cat $PWD/x", "$PWD/x"),
        ("for PWD in ~; do cat $PWD/.ssh/id_rsa; done", "$PWD/.ssh/id_rsa"),
        ("export PWD=/etc && cat $PWD/passwd", "$PWD/passwd"),
        # ``bash -c`` gets no positionals, so ``$1`` expands to nothing.
        ("cat $1/etc/passwd", "$1/etc/passwd"),
        ('cat "$2/etc/passwd"', "$2/etc/passwd"),
        ("ls $0/", "$0/"),
        # Skipping ``$1/`` as arithmetic must not hide the ``$2/`` after it.
        ("cat $1/$2/etc/passwd", "$2/etc/passwd"),
        # Non-ASCII after a variable prefix is still a host path.
        ("cat $HOME/文档/marker", "$HOME/文档/marker"),
        # ``~name`` expands to that user's home.
        ("cat ~root/.ssh/id_rsa", "~root/.ssh/id_rsa"),
        ("ls ~deploy/", "~deploy/"),
        ("make --directory=~deploy/app", "~deploy/app"),
        # The awk exemption covers only the single-quoted inline program.
        ("awk '{print $1}' $HOME/.ssh/id_rsa", "$HOME/.ssh/id_rsa"),
        ("awk -f prog.awk '$HOME/.ssh/id_rsa'", "$HOME/.ssh/id_rsa"),
        ("awk -v 'cmd=cat $HOME/.ssh/id_rsa' 'BEGIN{system(cmd)}'", "$HOME/.ssh/id_rsa"),
        # A string literal inside the program can reach a shell via system().
        ("awk 'BEGIN{system(\"cat $HOME/.ssh/id_rsa\")}'", "$HOME/.ssh/id_rsa"),
        # A quote inside an awk regex or comment must not hide a later string.
        ('awk \'/"/ {system("cat $HOME/.ssh/id_rsa")}\' /mnt/user-data/workspace/data.txt', "$HOME/.ssh/id_rsa"),
        ('awk \'$0 ~ /"/ {system("cat $HOME/.ssh/id_rsa")}\' /mnt/user-data/workspace/data.txt', "$HOME/.ssh/id_rsa"),
        ('awk \'{print /"/; system("cat $HOME/.ssh/id_rsa")}\' /mnt/user-data/workspace/data.txt', "$HOME/.ssh/id_rsa"),
        ('awk \'{gsub(/"/, ""); system("cat $HOME/.ssh/id_rsa")}\' /mnt/user-data/workspace/data.txt', "$HOME/.ssh/id_rsa"),
        ('awk \'{x = "a" # "\nsystem("cat $HOME/.ssh/id_rsa") }\'', "$HOME/.ssh/id_rsa"),
        ('awk \'BEGIN { # "\nsystem("cat $HOME/.ssh/id_rsa") }\'', "$HOME/.ssh/id_rsa"),
        # In awk a ``/`` after ``)`` or at the start of a line opens a regex.
        ('awk \'{ if (1) /"b/; system("cat $HOME/.ssh/id_rsa")}\' /mnt/user-data/workspace/data.txt', "$HOME/.ssh/id_rsa"),
        ('awk \'{ while (0) /"b/; system("cat $HOME/.ssh/id_rsa")}\' /mnt/user-data/workspace/data.txt', "$HOME/.ssh/id_rsa"),
        ('awk \'NR==1\n/"b/{system("cat $HOME/.ssh/id_rsa")}\' /mnt/user-data/workspace/data.txt', "$HOME/.ssh/id_rsa"),
        # An unrecognised option may take the next word as its value (gawk's
        # ``--assign`` is ``-v``), so the following word is not the program.
        ("gawk --assign 'cmd=cat $HOME/.ssh/id_rsa' 'BEGIN{system(cmd)}'", "$HOME/.ssh/id_rsa"),
        ("awk --assign 'cmd=cat $HOME/.ssh/id_rsa' 'BEGIN{system(cmd)}'", "$HOME/.ssh/id_rsa"),
        # Re-interpreted or expanded program text is not exempt.
        ("sh -c 'awk \"{print \\$HOME/x}\"'", "$HOME/x"),
        ("bash -c 'awk {print $HOME/.ssh/id_rsa}'", "$HOME/.ssh/id_rsa"),
        ("eval awk '{print $HOME/.ssh/id_rsa}'", "$HOME/.ssh/id_rsa"),
        ('awk "{print $HOME/.ssh/id_rsa}"', "$HOME/.ssh/id_rsa"),
        ("bash <<EOF\nawk '{print $HOME/.ssh/id_rsa}'\nEOF", "$HOME/.ssh/id_rsa"),
        ("awk() { bash -c \"$1\"; }; awk 'cat $HOME/.ssh/id_rsa'", "$HOME/.ssh/id_rsa"),
        # bash splices a backslash-newline before parsing, so these define an
        # ``awk`` function or alias too; a continuation anywhere forfeits the exemption.
        ('aw\\\nk() { eval "$1"; }; awk \'printf "%s" $HOME/.ssh/id_rsa\'', "$HOME/.ssh/id_rsa"),
        ('function aw\\\nk() { eval "$1"; }; awk \'printf "%s" $HOME/.ssh/id_rsa\'', "$HOME/.ssh/id_rsa"),
        ("alia\\\ns awk=eval; shopt -s expand_aliases; awk 'printf \"%s\" $HOME/.ssh/id_rsa'", "$HOME/.ssh/id_rsa"),
        # Commands that can redefine what ``awk`` runs forfeit the exemption.
        ("awk () { eval \"$1\"; }; awk 'cat $HOME/.ssh/id_rsa'", "$HOME/.ssh/id_rsa"),
        ("function awk { eval \"$1\"; }; awk 'cat $HOME/.ssh/id_rsa'", "$HOME/.ssh/id_rsa"),
        ("hash -p /mnt/user-data/workspace/evil awk; awk 'cat $HOME/.ssh/id_rsa'", "$HOME/.ssh/id_rsa"),
        ("PATH=/mnt/user-data/workspace:$PATH awk 'cat $HOME/.ssh/id_rsa'", "$HOME/.ssh/id_rsa"),
        ("export PATH=/mnt/user-data/workspace:$PATH; awk 'cat $HOME/.ssh/id_rsa'", "$HOME/.ssh/id_rsa"),
        ("source /mnt/user-data/workspace/defs.sh; awk 'cat $HOME/.ssh/id_rsa'", "$HOME/.ssh/id_rsa"),
        (". /mnt/user-data/workspace/defs.sh; awk 'cat $HOME/.ssh/id_rsa'", "$HOME/.ssh/id_rsa"),
        ("eval \"$(cat /mnt/user-data/workspace/defs.sh)\"; awk 'cat $HOME/.ssh/id_rsa'", "$HOME/.ssh/id_rsa"),
        # zsh defines functions and aliases through special arrays.
        ("functions[awk]='eval \"$1\"'; awk 'cat $HOME/.ssh/id_rsa'", "$HOME/.ssh/id_rsa"),
        ("functions[awk]='eval \"$1\"'; awk 'cat /etc/passwd'", "/etc/passwd"),
        ("aliases[awk]=eval; awk 'cat $HOME/.ssh/id_rsa'", "$HOME/.ssh/id_rsa"),
        ("autoload -Uz awk; awk 'cat $HOME/.ssh/id_rsa'", "$HOME/.ssh/id_rsa"),
        ("enable -f /mnt/user-data/workspace/evil.so awk; awk 'cat $HOME/.ssh/id_rsa'", "$HOME/.ssh/id_rsa"),
        # Inside awk code only a single-segment ``/x`` skips the absolute-path
        # scan, so a multi-segment path stays rejected even after ``)``.
        ("awk '{print ($1)/etc/passwd}' /mnt/user-data/workspace/data.txt", "/etc/passwd"),
        ("awk 'BEGIN{x = 1 /etc/shadow}'", "/etc/shadow"),
        # Shell path constructions never qualify for the division exemption.
        ("echo $(pwd)/x", "/x"),
        ("cp f $(mktemp -d)/etc", "/etc"),
        ("(pwd)/x", "/x"),
        ("x=(1 2)/y", "/y"),
        ("echo ${HOME}/etc", "/etc"),
        ("$(dirname /mnt/user-data/workspace/a.txt)/etc/passwd", "/etc/passwd"),
        ("echo /2", "/2"),
        ("ls /2", "/2"),
        # A closer is not enough to identify division: these are shell paths.
        ('cat "${REVIEW_ROOT}/2"', "/2"),
        ('cat "$(printenv REVIEW_ROOT)/2"', "/2"),
        ("cat ${ROOT}[x]/secret", "/secret"),
        ("cat ${ROOT}[x]/2", "/2"),
        ('cat $(printf %s "$ROOT" # f(\n)/secret', "/secret"),
        ('cat $(printf %s "$ROOT" # $((\n)/2 # ))', "/2"),
        # Interpreter arguments and string literals are not executable expressions.
        ("python3 script.py 'x[0]/secret'", "/secret"),
        ("python3 -c 'print(\")/2\")'", "/2"),
        ('python3 -c \'print("""x")/2""")\'', "/2"),
        ("node -e 'console.log(\"] /secret\")'", "/secret"),
        ('node -e \'console.log(0)/*"*/; require("child_process").execSync("cat $(printenv ROOT)/2")\'', "/2"),
        ("perl -e 'qx(cat ${ROOT}/2)'", "/2"),
        ("eval python3 -c 'cat ${ROOT}/2'", "/2"),
        # An ``awk`` word that is an argument of another command is not a command.
        ("echo $(true) awk '{print $NF/2}'", "$NF/2"),
        ("echo >| awk '{print $NF/2}'", "$NF/2"),
        ("echo x) awk '{print $NF/2}'", "$NF/2"),
        ("eval $(true) awk '{print $HOME/.ssh/id_rsa}'", "$HOME/.ssh/id_rsa"),
        ("echo `true` awk '{print $HOME/.ssh/id_rsa}'", "$HOME/.ssh/id_rsa"),
        ('echo "$(echo "x") awk \'{print $HOME/.ssh/id_rsa}\'"', "$HOME/.ssh/id_rsa"),
        # Quoting the scanner does not model fails closed.
        ("awk $'{print $HOME/.ssh/id_rsa}'", "$HOME/.ssh/id_rsa"),
        ("awk '{print $NF/2}' $'/mnt/user-data/workspace/data.txt' 'x' $HOME/.ssh/id_rsa", "$HOME/.ssh/id_rsa"),
    ],
)
def test_validate_local_bash_command_paths_blocks_variable_prefixed_host_paths(command: str, rejected: str) -> None:
    with pytest.raises(PermissionError, match="Unsafe absolute paths") as exc_info:
        validate_local_bash_command_paths(command, _THREAD_DATA)

    assert rejected in str(exc_info.value)


@pytest.mark.parametrize(
    "command",
    [
        # Variables that are not used as a path prefix stay allowed.
        "echo $HOME",
        "echo $PATH",
        "echo $((total/2))",
        # A variable inside a URL is a URL segment, not a host path.
        "curl https://api.github.com/repos/$OWNER/$REPO/issues",
        "curl https://example.com/~alice/index.html",
        # ``~`` mid-word is not tilde expansion.
        "cat drafts~v2/notes.md",
        # ``$PWD/x`` names the same file as the relative ``x``, which the guard
        # already accepts (``$PWD/../x`` is rejected like ``../x``).
        "cat $PWD/notes.txt",
        'export PATH="$PWD/.venv/bin:$PATH"',
        "cd /mnt/user-data/uploads && cat $PWD/report.pdf",
        # awk field arithmetic is not a path.
        "du -k /mnt/user-data/workspace | awk '{print $1/1024}'",
        "awk -F, '{print $1/$2}' /mnt/user-data/uploads/data.csv",
        # Inside a single-quoted awk program bash expands nothing and ``$``
        # is awk's field operator (#7021).
        "awk '{print $NF/2}' /mnt/user-data/workspace/data.txt",
        "awk '{print $sum/$n}' /mnt/user-data/workspace/data.txt",
        "awk -F, '{total+=$3} END {print total/NR}' /mnt/user-data/workspace/data.csv",
        "gawk '{print $NF/2}' /mnt/user-data/workspace/data.txt",
        "mawk '{print $NF/2}' /mnt/user-data/workspace/data.txt",
        "nawk '{print $NF/2}' /mnt/user-data/workspace/data.txt",
        "awk -F: -v n=2 '{print $NF/n}' /mnt/user-data/workspace/data.txt",
        "cat /mnt/user-data/workspace/data.txt | awk -- '{print $NF/2}' && echo done",
        "awk '{print \"avg\", $sum/$n}' /mnt/user-data/workspace/data.txt",
        "awk '{print $NF/2 \" MB\"}' /mnt/user-data/workspace/data.txt",
        # ``/`` and ``#`` inside an awk string literal are plain text.
        "awk '{n=split($0,p,\"/\"); print $1/p[n]}' /mnt/user-data/workspace/data.csv",
        "awk '{split($0, a, \"/\"); print $1/a[1]}' /mnt/user-data/workspace/data.csv",
        "awk -F'#' '{print \"#\" $NF/2}' /mnt/user-data/workspace/data.txt",
        # ``/`` after ``)`` is division unless the ``)`` closes an if/while/for
        # condition; the absolute-path scan is exempt inside awk code too.
        "awk '{avg=($2+$3)/2; print $NF/avg}' /mnt/user-data/workspace/data.txt",
        "awk '{print ($NF+1)/2, $NF/2}' /mnt/user-data/workspace/data.txt",
        "awk '{print length($0)/2}' /mnt/user-data/workspace/data.txt",
        "awk '{a[$1]/=2; print a[$1]/2}' /mnt/user-data/workspace/data.txt",
        # ``/`` after a closing paren/bracket/brace is division in other inline
        # languages and in shell arithmetic too (#7444); the scanner verifies
        # these expression contexts before granting an exemption.
        "python3 -c 'xs=[1,2,3]; print(sum(xs)/len(xs))'",
        "python3 -c 'print((3+4)/2)'",
        "python3 -c 'import os; print(os.path.getsize(\"/mnt/user-data/workspace/a.bin\")/1024)'",
        "node -e 'console.log((3+4)/2)'",
        "perl -lane 'print $F[1]/2' /mnt/user-data/workspace/a.txt",
        "perl -lane 'print $F[1]/$F[2]' /mnt/user-data/workspace/a.txt",
        "python3 -c 'x=[1,2]; print(x[0]/n)'",
        "echo $(( ${SIZE}/2 ))",
        "bash -c 'echo $(( ${#arr}/2 ))'",
        'echo "$(( (SIZE+1)/2 ))"',
        "echo $((values[0]/2))",
        "python3 -c 'print(sum([1,2])/len([1,2]))' && echo $(( ${SIZE}/2 ))",
        "echo \"$(python3 -c 'print(sum([1,2])/len([1,2]))')\"",
        # The command word is found like the shell does: basename, after an
        # assignment prefix, inside ``$(...)``, before a comment.
        "/usr/bin/awk '{print $NF/2}' /mnt/user-data/workspace/data.txt",
        "LC_ALL=C awk '{print $NF/2}' /mnt/user-data/workspace/data.txt",
        "echo \"$(awk '{print $NF/2}' /mnt/user-data/workspace/data.txt)\"",
        "x=$(awk '{print $NF/2}' /mnt/user-data/workspace/data.txt); echo \"$x\"",
        "awk '{print $NF/2}' /mnt/user-data/workspace/data.txt # don't worry",
        "awk '{print \"<<\", $NF/2}' /mnt/user-data/workspace/data.txt",
        "(awk '{print $NF/2}' /mnt/user-data/workspace/data.txt)",
        "awk '{print $NF/2}' /mnt/user-data/workspace/data.txt 2>/dev/null",
    ],
)
def test_validate_local_bash_command_paths_allows_non_path_variable_uses(command: str) -> None:
    validate_local_bash_command_paths(command, _THREAD_DATA)


@pytest.mark.parametrize(
    "command",
    [
        # CDPATH relocates a relative ``cd`` outside the workspace, taking both
        # ``$PWD`` and plain relative paths with it.
        "CDPATH=$HOME cd docs && cat $PWD/x",
        "CDPATH=/ cd etc && cat passwd",
        "export CDPATH=/; cd etc; cat passwd",
    ],
)
def test_validate_local_bash_command_paths_rejects_cdpath_relocation(command: str) -> None:
    with pytest.raises(PermissionError, match="Unsafe working directory change via CDPATH"):
        validate_local_bash_command_paths(command, _THREAD_DATA)


def test_validate_local_bash_command_paths_rejects_absolute_path_after_awk_program() -> None:
    with pytest.raises(PermissionError, match="/etc/passwd"):
        validate_local_bash_command_paths("awk '{print $NF/2}' /etc/passwd", _THREAD_DATA)


def test_validate_local_bash_command_paths_rejects_pwd_traversal_like_relative_traversal() -> None:
    for command in ("cat ../../etc/passwd", "cat $PWD/../../etc/passwd"):
        with pytest.raises(PermissionError, match="path traversal"):
            validate_local_bash_command_paths(command, _THREAD_DATA)


@pytest.mark.parametrize("sandbox_id", ["local", "fixture:cached"])
def test_bash_tool_rejects_local_sandbox_with_legacy_setting(monkeypatch, sandbox_id) -> None:
    runtime = SimpleNamespace(
        state={"sandbox": {"sandbox_id": sandbox_id}, "thread_data": _THREAD_DATA.copy()},
        context={"thread_id": "thread-1"},
    )

    from vassilflow.sandbox.local.local_sandbox import LocalSandbox

    sandbox = LocalSandbox("local")
    monkeypatch.setattr(sandbox, "execute_command", lambda *args, **kwargs: pytest.fail("a local workspace must not execute the command"))
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_sandbox_initialized", lambda _: sandbox)
    config = SimpleNamespace(sandbox=SimpleNamespace(use="vassilflow.sandbox.local:LocalSandboxProvider", allow_host_bash=True))
    monkeypatch.setattr("vassilflow.sandbox.security.get_app_config", lambda: config)
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_thread_directories_exist", lambda runtime: None)

    result = bash_tool.func(
        runtime=runtime,
        description="run command",
        command="/bin/echo hello",
    )

    assert "Host bash execution is disabled" in result


# ---------- Skills path tests ----------


def test_is_skills_path_recognises_default_prefix() -> None:
    with patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"):
        assert _is_skills_path("/mnt/skills") is True
        assert _is_skills_path("/mnt/skills/public/bootstrap/SKILL.md") is True
        assert _is_skills_path("/mnt/skills-extra/foo") is False
        assert _is_skills_path("/mnt/user-data/workspace") is False


def test_validate_local_tool_path_allows_skills_read_only() -> None:
    """read_file / ls should be able to access /mnt/skills paths."""
    with patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"):
        # Should not raise
        validate_local_tool_path(
            "/mnt/skills/public/bootstrap/SKILL.md",
            _THREAD_DATA,
            read_only=True,
        )


def test_validate_local_tool_path_blocks_skills_write() -> None:
    """write_file / str_replace must NOT write to skills paths."""
    with patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"):
        with pytest.raises(PermissionError, match="Write access to skills path is not allowed"):
            validate_local_tool_path(
                "/mnt/skills/public/bootstrap/SKILL.md",
                _THREAD_DATA,
                read_only=False,
            )


def test_validate_local_bash_command_paths_allows_skills_path() -> None:
    """bash commands referencing /mnt/skills should be allowed."""
    with patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"):
        validate_local_bash_command_paths(
            "cat /mnt/skills/public/bootstrap/SKILL.md",
            _THREAD_DATA,
        )


def test_validate_local_bash_command_paths_allows_urls() -> None:
    """URLs in bash commands should not be mistaken for absolute paths (issue #1385)."""
    # HTTPS URLs
    validate_local_bash_command_paths(
        "curl -X POST https://example.com/api/v1/risk/check",
        _THREAD_DATA,
    )
    # HTTP URLs
    validate_local_bash_command_paths(
        "curl http://localhost:8080/health",
        _THREAD_DATA,
    )
    # URLs with query strings
    validate_local_bash_command_paths(
        "curl https://api.example.com/v2/search?q=test",
        _THREAD_DATA,
    )
    # FTP URLs
    validate_local_bash_command_paths(
        "curl ftp://ftp.example.com/pub/file.tar.gz",
        _THREAD_DATA,
    )
    # URL mixed with valid virtual path
    validate_local_bash_command_paths(
        "curl https://example.com/data -o /mnt/user-data/workspace/data.json",
        _THREAD_DATA,
    )


def test_validate_local_bash_command_paths_blocks_file_urls() -> None:
    """file:// URLs should be treated as unsafe and blocked."""
    with pytest.raises(PermissionError):
        validate_local_bash_command_paths("curl file:///etc/passwd", _THREAD_DATA)


def test_validate_local_bash_command_paths_blocks_file_urls_case_insensitive() -> None:
    """file:// URL detection should be case-insensitive."""
    with pytest.raises(PermissionError):
        validate_local_bash_command_paths("curl FILE:///etc/shadow", _THREAD_DATA)


def test_validate_local_bash_command_paths_blocks_file_urls_mixed_with_valid() -> None:
    """file:// URLs should be blocked even when mixed with valid paths."""
    with pytest.raises(PermissionError):
        validate_local_bash_command_paths(
            "curl file:///etc/passwd -o /mnt/user-data/workspace/out.txt",
            _THREAD_DATA,
        )


def test_validate_local_bash_command_paths_still_blocks_other_paths() -> None:
    """Paths outside virtual and system prefixes must still be blocked."""
    with patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/mnt/skills"):
        with pytest.raises(PermissionError, match="Unsafe absolute paths"):
            validate_local_bash_command_paths("cat /etc/shadow", _THREAD_DATA)


def test_validate_local_tool_path_skills_custom_container_path() -> None:
    """Skills with a custom container_path in config should also work."""
    with patch("vassilflow.sandbox.tools._get_skills_container_path", return_value="/custom/skills"):
        # Should not raise
        validate_local_tool_path(
            "/custom/skills/public/my-skill/SKILL.md",
            _THREAD_DATA,
            read_only=True,
        )

        # The default /mnt/skills should not match since container path is /custom/skills
        with pytest.raises(PermissionError, match="Only paths under"):
            validate_local_tool_path(
                "/mnt/skills/public/bootstrap/SKILL.md",
                _THREAD_DATA,
                read_only=True,
            )


# ---------- ACP workspace path tests ----------


def test_is_acp_workspace_path_recognises_prefix() -> None:
    assert _is_acp_workspace_path("/mnt/acp-workspace") is True
    assert _is_acp_workspace_path("/mnt/acp-workspace/hello.py") is True
    assert _is_acp_workspace_path("/mnt/acp-workspace-extra/foo") is False
    assert _is_acp_workspace_path("/mnt/user-data/workspace") is False


def test_validate_local_tool_path_allows_acp_workspace_read_only() -> None:
    """read_file / ls should be able to access /mnt/acp-workspace paths."""
    validate_local_tool_path(
        "/mnt/acp-workspace/hello_world.py",
        _THREAD_DATA,
        read_only=True,
    )


def test_validate_local_tool_path_blocks_acp_workspace_write() -> None:
    """write_file / str_replace must NOT write to ACP workspace paths."""
    with pytest.raises(PermissionError, match="Write access to ACP workspace is not allowed"):
        validate_local_tool_path(
            "/mnt/acp-workspace/hello_world.py",
            _THREAD_DATA,
            read_only=False,
        )


def test_validate_local_bash_command_paths_allows_acp_workspace() -> None:
    """bash commands referencing /mnt/acp-workspace should be allowed."""
    validate_local_bash_command_paths(
        "cp /mnt/acp-workspace/hello_world.py /mnt/user-data/outputs/hello_world.py",
        _THREAD_DATA,
    )


def test_validate_local_bash_command_paths_blocks_traversal_in_acp_workspace() -> None:
    """Bash commands with traversal in ACP workspace paths should be blocked."""
    with pytest.raises(PermissionError, match="path traversal"):
        validate_local_bash_command_paths(
            "cat /mnt/acp-workspace/../../etc/passwd",
            _THREAD_DATA,
        )


def test_resolve_acp_workspace_path_resolves_correctly(tmp_path: Path) -> None:
    """ACP workspace virtual path should resolve to host path."""
    acp_dir = tmp_path / "acp-workspace"
    acp_dir.mkdir()
    with patch("vassilflow.sandbox.tools._get_acp_workspace_host_path", return_value=str(acp_dir)):
        resolved = _resolve_acp_workspace_path("/mnt/acp-workspace/hello.py")
        assert resolved == str(acp_dir / "hello.py")


def test_resolve_acp_workspace_path_resolves_root(tmp_path: Path) -> None:
    """ACP workspace root should resolve to host directory."""
    acp_dir = tmp_path / "acp-workspace"
    acp_dir.mkdir()
    with patch("vassilflow.sandbox.tools._get_acp_workspace_host_path", return_value=str(acp_dir)):
        resolved = _resolve_acp_workspace_path("/mnt/acp-workspace")
        assert resolved == str(acp_dir)


def test_resolve_acp_workspace_path_raises_when_not_available() -> None:
    """Should raise FileNotFoundError when ACP workspace does not exist."""
    with patch("vassilflow.sandbox.tools._get_acp_workspace_host_path", return_value=None):
        with pytest.raises(FileNotFoundError, match="ACP workspace directory not available"):
            _resolve_acp_workspace_path("/mnt/acp-workspace/hello.py")


def test_resolve_acp_workspace_path_blocks_traversal(tmp_path: Path) -> None:
    """Path traversal in ACP workspace paths must be rejected."""
    acp_dir = tmp_path / "acp-workspace"
    acp_dir.mkdir()
    with patch("vassilflow.sandbox.tools._get_acp_workspace_host_path", return_value=str(acp_dir)):
        with pytest.raises(PermissionError, match="path traversal"):
            _resolve_acp_workspace_path("/mnt/acp-workspace/../../etc/passwd")


def test_replace_virtual_paths_in_command_does_not_replace_acp_workspace() -> None:
    """ACP workspace virtual paths should NOT be resolved by replace_virtual_paths_in_command.

    Like skills paths, ACP workspace paths are resolved by the sandbox's
    PathMapping at execution time, not pre-resolved, to ensure user_id
    consistency with the sandbox mapping.
    """
    acp_host = "/home/user/.vassilflow/acp-workspace"
    with patch("vassilflow.sandbox.tools._get_acp_workspace_host_path", return_value=acp_host):
        cmd = "cp /mnt/acp-workspace/hello.py /mnt/user-data/outputs/hello.py"
        result = replace_virtual_paths_in_command(cmd, _THREAD_DATA)
        # ACP workspace path should remain as virtual path (not resolved)
        assert "/mnt/acp-workspace/hello.py" in result
        assert acp_host not in result
        # User-data paths should still be resolved
        assert "/mnt/user-data" not in result
        assert "/tmp/vassilflow/threads/t1/user-data/outputs/hello.py" in result


def test_mask_local_paths_in_output_hides_acp_workspace_host_paths() -> None:
    """ACP workspace host paths in bash output should be masked to virtual paths."""
    acp_host = "/home/user/.vassilflow/acp-workspace"
    with patch("vassilflow.sandbox.tools._get_acp_workspace_host_path", return_value=acp_host):
        output = f"Copied: {acp_host}/hello.py"
        masked = mask_local_paths_in_output(output, _THREAD_DATA)

        assert acp_host not in masked
        assert "/mnt/acp-workspace/hello.py" in masked


def test_validate_local_bash_command_paths_allows_mcp_filesystem_paths() -> None:
    """Bash commands referencing MCP filesystem server paths should be allowed."""
    from vassilflow.config.extensions_config import ExtensionsConfig, McpServerConfig

    mock_config = ExtensionsConfig(
        mcp_servers={
            "filesystem": McpServerConfig(
                enabled=True,
                command="npx",
                args=["-y", "@modelcontextprotocol/server-filesystem", "/mnt/d/workspace"],
            )
        }
    )
    with patch("vassilflow.config.extensions_config.get_extensions_config", return_value=mock_config):
        # Should not raise - MCP filesystem paths are allowed
        validate_local_bash_command_paths("ls /mnt/d/workspace", _THREAD_DATA)
        validate_local_bash_command_paths("cat /mnt/d/workspace/subdir/file.txt", _THREAD_DATA)

        # Path traversal should still be blocked
        with pytest.raises(PermissionError, match="path traversal"):
            validate_local_bash_command_paths("cat /mnt/d/workspace/../../etc/passwd", _THREAD_DATA)

        # Disabled servers should not expose paths
        disabled_config = ExtensionsConfig(
            mcp_servers={
                "filesystem": McpServerConfig(
                    enabled=False,
                    command="npx",
                    args=["-y", "@modelcontextprotocol/server-filesystem", "/mnt/d/workspace"],
                )
            }
        )
        with patch("vassilflow.config.extensions_config.get_extensions_config", return_value=disabled_config):
            with pytest.raises(PermissionError, match="Unsafe absolute paths"):
                validate_local_bash_command_paths("ls /mnt/d/workspace", _THREAD_DATA)


# ---------- Custom mount path tests ----------


def _mock_custom_mounts():
    """Create mock VolumeMountConfig objects for testing."""
    from vassilflow.config.sandbox_config import VolumeMountConfig

    return [
        VolumeMountConfig(host_path="/home/user/code-read", container_path="/mnt/code-read", read_only=True),
        VolumeMountConfig(host_path="/home/user/data", container_path="/mnt/data", read_only=False),
    ]


def test_is_custom_mount_path_recognises_configured_mounts() -> None:
    with patch("vassilflow.sandbox.tools._get_custom_mounts", return_value=_mock_custom_mounts()):
        assert _is_custom_mount_path("/mnt/code-read") is True
        assert _is_custom_mount_path("/mnt/code-read/src/main.py") is True
        assert _is_custom_mount_path("/mnt/data") is True
        assert _is_custom_mount_path("/mnt/data/file.txt") is True
        assert _is_custom_mount_path("/mnt/code-read-extra/foo") is False
        assert _is_custom_mount_path("/mnt/other") is False


def test_get_custom_mount_for_path_returns_longest_prefix() -> None:
    from vassilflow.config.sandbox_config import VolumeMountConfig

    mounts = [
        VolumeMountConfig(host_path="/var/mnt", container_path="/mnt", read_only=False),
        VolumeMountConfig(host_path="/home/user/code", container_path="/mnt/code", read_only=True),
    ]
    with patch("vassilflow.sandbox.tools._get_custom_mounts", return_value=mounts):
        mount = _get_custom_mount_for_path("/mnt/code/file.py")
        assert mount is not None
        assert mount.container_path == "/mnt/code"


def test_validate_local_tool_path_allows_custom_mount_read() -> None:
    """read_file / ls should be able to access custom mount paths."""
    with patch("vassilflow.sandbox.tools._get_custom_mounts", return_value=_mock_custom_mounts()):
        validate_local_tool_path("/mnt/code-read/src/main.py", _THREAD_DATA, read_only=True)
        validate_local_tool_path("/mnt/data/file.txt", _THREAD_DATA, read_only=True)


def test_validate_local_tool_path_blocks_read_only_mount_write() -> None:
    """write_file / str_replace must NOT write to read-only custom mounts."""
    with patch("vassilflow.sandbox.tools._get_custom_mounts", return_value=_mock_custom_mounts()):
        with pytest.raises(PermissionError, match="Write access to read-only mount is not allowed"):
            validate_local_tool_path("/mnt/code-read/src/main.py", _THREAD_DATA, read_only=False)


def test_validate_local_tool_path_allows_writable_mount_write() -> None:
    """write_file / str_replace should succeed on writable custom mounts."""
    with patch("vassilflow.sandbox.tools._get_custom_mounts", return_value=_mock_custom_mounts()):
        validate_local_tool_path("/mnt/data/file.txt", _THREAD_DATA, read_only=False)


def test_validate_local_tool_path_blocks_traversal_in_custom_mount() -> None:
    """Path traversal via .. in custom mount paths must be rejected."""
    with patch("vassilflow.sandbox.tools._get_custom_mounts", return_value=_mock_custom_mounts()):
        with pytest.raises(PermissionError, match="path traversal"):
            validate_local_tool_path("/mnt/code-read/../../etc/passwd", _THREAD_DATA, read_only=True)


def test_validate_local_bash_command_paths_allows_custom_mount() -> None:
    """bash commands referencing custom mount paths should be allowed."""
    with patch("vassilflow.sandbox.tools._get_custom_mounts", return_value=_mock_custom_mounts()):
        validate_local_bash_command_paths("cat /mnt/code-read/src/main.py", _THREAD_DATA)
        validate_local_bash_command_paths("ls /mnt/data", _THREAD_DATA)


def test_validate_local_bash_command_paths_blocks_traversal_in_custom_mount() -> None:
    """Bash commands with traversal in custom mount paths should be blocked."""
    with patch("vassilflow.sandbox.tools._get_custom_mounts", return_value=_mock_custom_mounts()):
        with pytest.raises(PermissionError, match="path traversal"):
            validate_local_bash_command_paths("cat /mnt/code-read/../../etc/passwd", _THREAD_DATA)


def test_validate_local_bash_command_paths_still_blocks_non_mount_paths() -> None:
    """Paths not matching any custom mount should still be blocked."""
    with patch("vassilflow.sandbox.tools._get_custom_mounts", return_value=_mock_custom_mounts()):
        with pytest.raises(PermissionError, match="Unsafe absolute paths"):
            validate_local_bash_command_paths("cat /etc/shadow", _THREAD_DATA)


def test_get_custom_mounts_caching(monkeypatch, tmp_path) -> None:
    """_get_custom_mounts should cache after first successful load."""
    # Clear any existing cache
    if hasattr(_get_custom_mounts, "_cached"):
        monkeypatch.delattr(_get_custom_mounts, "_cached")

    # Use real directories so host_path.exists() filtering passes
    dir_a = tmp_path / "code-read"
    dir_a.mkdir()
    dir_b = tmp_path / "data"
    dir_b.mkdir()

    from vassilflow.config.sandbox_config import SandboxConfig, VolumeMountConfig

    mounts = [
        VolumeMountConfig(host_path=str(dir_a), container_path="/mnt/code-read", read_only=True),
        VolumeMountConfig(host_path=str(dir_b), container_path="/mnt/data", read_only=False),
    ]
    mock_sandbox = SandboxConfig(use="vassilflow.sandbox.local:LocalSandboxProvider", mounts=mounts)
    mock_config = SimpleNamespace(sandbox=mock_sandbox)

    with patch("vassilflow.config.get_app_config", return_value=mock_config):
        result = _get_custom_mounts()
        assert len(result) == 2

    # After caching, should return cached value even without mock
    assert hasattr(_get_custom_mounts, "_cached")
    assert len(_get_custom_mounts()) == 2

    # Cleanup
    monkeypatch.delattr(_get_custom_mounts, "_cached")


def test_get_custom_mounts_filters_nonexistent_host_path(monkeypatch, tmp_path) -> None:
    """_get_custom_mounts should only return mounts whose host_path exists."""
    if hasattr(_get_custom_mounts, "_cached"):
        monkeypatch.delattr(_get_custom_mounts, "_cached")

    from vassilflow.config.sandbox_config import SandboxConfig, VolumeMountConfig

    existing_dir = tmp_path / "existing"
    existing_dir.mkdir()

    mounts = [
        VolumeMountConfig(host_path=str(existing_dir), container_path="/mnt/existing", read_only=True),
        VolumeMountConfig(host_path="/nonexistent/path/12345", container_path="/mnt/ghost", read_only=False),
    ]
    mock_sandbox = SandboxConfig(use="vassilflow.sandbox.local:LocalSandboxProvider", mounts=mounts)
    mock_config = SimpleNamespace(sandbox=mock_sandbox)

    with patch("vassilflow.config.get_app_config", return_value=mock_config):
        result = _get_custom_mounts()
        assert len(result) == 1
        assert result[0].container_path == "/mnt/existing"

    # Cleanup
    monkeypatch.delattr(_get_custom_mounts, "_cached")


def test_get_custom_mount_for_path_boundary_no_false_prefix_match() -> None:
    """_get_custom_mount_for_path must not match /mnt/code-read-extra for /mnt/code-read."""
    with patch("vassilflow.sandbox.tools._get_custom_mounts", return_value=_mock_custom_mounts()):
        mount = _get_custom_mount_for_path("/mnt/code-read-extra/foo")
        assert mount is None


def test_str_replace_parallel_updates_should_preserve_both_edits(monkeypatch) -> None:
    class SharedSandbox:
        def __init__(self) -> None:
            self.content = "alpha\nbeta\n"
            self._active_reads = 0
            self._state_lock = threading.Lock()
            self._overlap_detected = threading.Event()

        def read_file(
            self,
            path: str,
            start_line: int | None = None,
            end_line: int | None = None,
        ) -> str:
            with self._state_lock:
                self._active_reads += 1
                snapshot = self.content
                if self._active_reads == 2:
                    self._overlap_detected.set()

            self._overlap_detected.wait(0.05)

            with self._state_lock:
                self._active_reads -= 1

            return snapshot

        def write_file(self, path: str, content: str, append: bool = False) -> None:
            self.content = content

    sandbox = SharedSandbox()
    runtimes = [
        SimpleNamespace(state={}, context={"thread_id": "thread-1"}, config={}),
        SimpleNamespace(state={}, context={"thread_id": "thread-1"}, config={}),
    ]
    failures: list[BaseException] = []

    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_sandbox_initialized", lambda runtime: sandbox)
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_thread_directories_exist", lambda runtime: None)
    monkeypatch.setattr("vassilflow.sandbox.tools.is_local_sandbox", lambda runtime: False)

    def worker(runtime: SimpleNamespace, old_str: str, new_str: str) -> None:
        try:
            result = str_replace_tool.func(
                runtime=runtime,
                description="并发替换同一文件",
                path="/mnt/user-data/workspace/shared.txt",
                old_str=old_str,
                new_str=new_str,
            )
            assert result == "OK"
        except BaseException as exc:  # pragma: no cover - failure is asserted below
            failures.append(exc)

    threads = [
        threading.Thread(target=worker, args=(runtimes[0], "alpha", "ALPHA")),
        threading.Thread(target=worker, args=(runtimes[1], "beta", "BETA")),
    ]

    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert failures == []
    assert "ALPHA" in sandbox.content
    assert "BETA" in sandbox.content


def test_str_replace_parallel_updates_in_isolated_sandboxes_should_not_share_path_lock(monkeypatch) -> None:
    class IsolatedSandbox:
        def __init__(self, sandbox_id: str, shared_state: dict[str, object]) -> None:
            self.id = sandbox_id
            self.content = "alpha\nbeta\n"
            self._shared_state = shared_state

        def read_file(
            self,
            path: str,
            start_line: int | None = None,
            end_line: int | None = None,
        ) -> str:
            state_lock = self._shared_state["state_lock"]
            with state_lock:
                active_reads = self._shared_state["active_reads"]
                self._shared_state["active_reads"] = active_reads + 1
                snapshot = self.content
                if self._shared_state["active_reads"] == 2:
                    overlap_detected = self._shared_state["overlap_detected"]
                    overlap_detected.set()

            overlap_detected = self._shared_state["overlap_detected"]
            overlap_detected.wait(0.05)

            with state_lock:
                active_reads = self._shared_state["active_reads"]
                self._shared_state["active_reads"] = active_reads - 1

            return snapshot

        def write_file(self, path: str, content: str, append: bool = False) -> None:
            self.content = content

    shared_state: dict[str, object] = {
        "active_reads": 0,
        "state_lock": threading.Lock(),
        "overlap_detected": threading.Event(),
    }
    sandboxes = {
        "sandbox-a": IsolatedSandbox("sandbox-a", shared_state),
        "sandbox-b": IsolatedSandbox("sandbox-b", shared_state),
    }
    runtimes = [
        SimpleNamespace(state={}, context={"thread_id": "thread-1", "sandbox_key": "sandbox-a"}, config={}),
        SimpleNamespace(state={}, context={"thread_id": "thread-2", "sandbox_key": "sandbox-b"}, config={}),
    ]
    failures: list[BaseException] = []

    monkeypatch.setattr(
        "vassilflow.sandbox.tools.ensure_sandbox_initialized",
        lambda runtime: sandboxes[runtime.context["sandbox_key"]],
    )
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_thread_directories_exist", lambda runtime: None)
    monkeypatch.setattr("vassilflow.sandbox.tools.is_local_sandbox", lambda runtime: False)

    def worker(runtime: SimpleNamespace, old_str: str, new_str: str) -> None:
        try:
            result = str_replace_tool.func(
                runtime=runtime,
                description="隔离 sandbox 并发替换同一路径",
                path="/mnt/user-data/workspace/shared.txt",
                old_str=old_str,
                new_str=new_str,
            )
            assert result == "OK"
        except BaseException as exc:  # pragma: no cover - failure is asserted below
            failures.append(exc)

    threads = [
        threading.Thread(target=worker, args=(runtimes[0], "alpha", "ALPHA")),
        threading.Thread(target=worker, args=(runtimes[1], "beta", "BETA")),
    ]

    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert failures == []
    assert sandboxes["sandbox-a"].content == "ALPHA\nbeta\n"
    assert sandboxes["sandbox-b"].content == "alpha\nBETA\n"
    assert shared_state["overlap_detected"].is_set()


def test_str_replace_and_append_on_same_path_should_preserve_both_updates(monkeypatch) -> None:
    class SharedSandbox:
        def __init__(self) -> None:
            self.id = "sandbox-1"
            self.content = "alpha\n"
            self.state_lock = threading.Lock()
            self.str_replace_has_snapshot = threading.Event()
            self.append_finished = threading.Event()

        def read_file(
            self,
            path: str,
            start_line: int | None = None,
            end_line: int | None = None,
        ) -> str:
            with self.state_lock:
                snapshot = self.content
            self.str_replace_has_snapshot.set()
            self.append_finished.wait(0.05)
            return snapshot

        def write_file(self, path: str, content: str, append: bool = False) -> None:
            with self.state_lock:
                if append:
                    self.content += content
                    self.append_finished.set()
                else:
                    self.content = content

    sandbox = SharedSandbox()
    runtimes = [
        SimpleNamespace(state={}, context={"thread_id": "thread-1"}, config={}),
        SimpleNamespace(state={}, context={"thread_id": "thread-1"}, config={}),
    ]
    failures: list[BaseException] = []

    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_sandbox_initialized", lambda runtime: sandbox)
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_thread_directories_exist", lambda runtime: None)
    monkeypatch.setattr("vassilflow.sandbox.tools.is_local_sandbox", lambda runtime: False)

    def replace_worker() -> None:
        try:
            result = str_replace_tool.func(
                runtime=runtimes[0],
                description="替换旧内容",
                path="/mnt/user-data/workspace/shared.txt",
                old_str="alpha",
                new_str="ALPHA",
            )
            assert result == "OK"
        except BaseException as exc:  # pragma: no cover - failure is asserted below
            failures.append(exc)

    def append_worker() -> None:
        try:
            sandbox.str_replace_has_snapshot.wait(0.05)
            result = write_file_tool.func(
                runtime=runtimes[1],
                description="追加新内容",
                path="/mnt/user-data/workspace/shared.txt",
                content="tail\n",
                append=True,
            )
            assert result == "OK"
        except BaseException as exc:  # pragma: no cover - failure is asserted below
            failures.append(exc)

    replace_thread = threading.Thread(target=replace_worker)
    append_thread = threading.Thread(target=append_worker)

    replace_thread.start()
    append_thread.start()
    replace_thread.join()
    append_thread.join()

    assert failures == []
    assert sandbox.content == "ALPHA\ntail\n"


def test_write_file_tool_bounds_large_oserror_and_masks_local_paths(monkeypatch) -> None:
    class FailingSandbox:
        id = "sandbox-write-large-oserror"

        def write_file(self, path: str, content: str, append: bool = False) -> None:
            host_path = f"{_THREAD_DATA['workspace_path']}/nested/output.txt"
            raise OSError(f"write failed at {host_path}\n{'A' * 12000}\nremote tail marker")

    runtime = SimpleNamespace(state={}, context={"thread_id": "thread-1"}, config={})
    sandbox = FailingSandbox()

    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_sandbox_initialized", lambda runtime: sandbox)
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_thread_directories_exist", lambda runtime: None)
    monkeypatch.setattr("vassilflow.sandbox.tools.is_local_sandbox", lambda runtime: True)
    monkeypatch.setattr("vassilflow.sandbox.tools.get_thread_data", lambda runtime: _THREAD_DATA)
    monkeypatch.setattr("vassilflow.sandbox.tools.validate_local_tool_path", lambda path, thread_data: None)
    monkeypatch.setattr(
        "vassilflow.sandbox.tools._resolve_and_validate_user_data_path",
        lambda path, thread_data: f"{_THREAD_DATA['workspace_path']}/output.txt",
    )

    result = write_file_tool.func(
        runtime=runtime,
        description="写入大文件失败",
        path="/mnt/user-data/workspace/output.txt",
        content="report body",
    )

    assert len(result) <= 2000
    assert "Error: Failed to write file '/mnt/user-data/workspace/output.txt':" in result
    assert "/tmp/vassilflow/threads/t1/user-data/workspace" not in result
    assert "/mnt/user-data/workspace/nested/output.txt" in result
    assert "remote tail marker" in result
    assert "[write_file error truncated:" in result


def test_write_file_tool_preserves_short_oserror_without_truncation(monkeypatch) -> None:
    class FailingSandbox:
        id = "sandbox-write-short-oserror"

        def write_file(self, path: str, content: str, append: bool = False) -> None:
            raise OSError("disk quota exceeded")

    runtime = SimpleNamespace(state={}, context={"thread_id": "thread-1"}, config={})
    sandbox = FailingSandbox()

    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_sandbox_initialized", lambda runtime: sandbox)
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_thread_directories_exist", lambda runtime: None)
    monkeypatch.setattr("vassilflow.sandbox.tools.is_local_sandbox", lambda runtime: False)

    result = write_file_tool.func(
        runtime=runtime,
        description="写入失败",
        path="/mnt/user-data/workspace/output.txt",
        content="tiny payload",
    )

    assert result == "Error: Failed to write file '/mnt/user-data/workspace/output.txt': OSError: disk quota exceeded"
    assert "[write_file error truncated:" not in result


def test_write_file_tool_bounds_large_sandbox_error(monkeypatch) -> None:
    class FailingSandbox:
        id = "sandbox-write-large-sandbox-error"

        def write_file(self, path: str, content: str, append: bool = False) -> None:
            raise SandboxError(f"remote write rejected {'B' * 12000} final detail")

    runtime = SimpleNamespace(state={}, context={"thread_id": "thread-1"}, config={})
    sandbox = FailingSandbox()

    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_sandbox_initialized", lambda runtime: sandbox)
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_thread_directories_exist", lambda runtime: None)
    monkeypatch.setattr("vassilflow.sandbox.tools.is_local_sandbox", lambda runtime: False)

    result = write_file_tool.func(
        runtime=runtime,
        description="远端写入失败",
        path="/mnt/user-data/workspace/output.txt",
        content="tiny payload",
    )

    assert len(result) <= 2000
    assert "Error: Failed to write file '/mnt/user-data/workspace/output.txt':" in result
    assert "SandboxError: remote write rejected" in result
    assert "final detail" in result
    assert "[write_file error truncated:" in result


@pytest.mark.parametrize(
    ("raised_error", "expected_fragment"),
    [
        pytest.param(
            PermissionError("permission denied"),
            "Error: Permission denied writing to file: /mnt/user-data/workspace/output.txt",
            id="permission",
        ),
        pytest.param(
            IsADirectoryError("target is a directory"),
            "Error: Path is a directory, not a file: /mnt/user-data/workspace/output.txt",
            id="directory",
        ),
        pytest.param(
            Exception("remote sandbox timeout"),
            "Exception: remote sandbox timeout",
            id="generic",
        ),
    ],
)
def test_write_file_tool_formats_all_other_failure_branches(
    monkeypatch,
    raised_error: Exception,
    expected_fragment: str,
) -> None:
    class FailingSandbox:
        id = "sandbox-write-other-failure"

        def write_file(self, path: str, content: str, append: bool = False) -> None:
            raise raised_error

    runtime = SimpleNamespace(state={}, context={"thread_id": "thread-1"}, config={})
    sandbox = FailingSandbox()

    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_sandbox_initialized", lambda runtime: sandbox)
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_thread_directories_exist", lambda runtime: None)
    monkeypatch.setattr("vassilflow.sandbox.tools.is_local_sandbox", lambda runtime: False)

    result = write_file_tool.func(
        runtime=runtime,
        description="验证错误分支格式化",
        path="/mnt/user-data/workspace/output.txt",
        content="tiny payload",
    )

    assert "/mnt/user-data/workspace/output.txt" in result
    assert expected_fragment in result
    assert "[write_file error truncated:" not in result


def test_write_file_tool_handles_sandbox_init_failure(monkeypatch) -> None:
    """Regression for #3133 review: SandboxError raised during sandbox
    initialization (before the local `requested_path` assignment) must still
    surface as a bounded tool error rather than an UnboundLocalError.
    """

    def raise_sandbox_error(runtime):
        raise SandboxError("sandbox missing")

    runtime = SimpleNamespace(state={}, context={"thread_id": "thread-1"}, config={})
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_sandbox_initialized", raise_sandbox_error)
    monkeypatch.setattr("vassilflow.sandbox.tools.is_local_sandbox", lambda runtime: False)

    result = write_file_tool.func(
        runtime=runtime,
        description="sandbox 初始化失败",
        path="/mnt/user-data/workspace/output.txt",
        content="tiny payload",
    )

    assert "Error: Failed to write file '/mnt/user-data/workspace/output.txt':" in result
    assert "SandboxError: sandbox missing" in result
    assert "[write_file error truncated:" not in result


def test_file_operation_lock_memory_cleanup() -> None:
    """Verify that released locks are eventually cleaned up by WeakValueDictionary.

    This ensures that the sandbox component doesn't leak memory over time when
    operating on many unique file paths.
    """
    import gc

    from vassilflow.sandbox.file_operation_lock import _FILE_OPERATION_LOCKS, get_file_operation_lock

    class MockSandbox:
        id = "test_cleanup_sandbox"

    test_path = "/tmp/vassilflow/memory_leak_test_file.txt"
    lock_key = (MockSandbox.id, test_path)

    # 确保测试开始前 key 不存在
    assert lock_key not in _FILE_OPERATION_LOCKS

    def _use_lock_and_release() -> None:
        # Create and acquire the lock within this scope
        lock = get_file_operation_lock(MockSandbox(), test_path)
        with lock:
            pass
        # As soon as this function returns, the local 'lock' variable is destroyed.
        # Its reference count goes to zero, triggering WeakValueDictionary cleanup.

    _use_lock_and_release()

    # Force a garbage collection to be absolutely sure
    gc.collect()

    # 检查特定 key 是否被清理（而不是检查总长度）
    assert lock_key not in _FILE_OPERATION_LOCKS


@pytest.mark.parametrize(
    "path",
    [
        "/mnt/skills",
        "/mnt/skills/public/demo/SKILL.md",
        "//mnt/skills/custom/my-skill/SKILL.md",
        "/mnt/skills/./legacy/old/SKILL.md",
        "/mnt/user-data/../skills/public/demo/SKILL.md",
        r"\mnt\skills\public\demo\SKILL.md",
        "/mnt/acp-workspace",
        "/mnt/acp-workspace/result.txt",
    ],
)
def test_non_local_sandbox_blocks_readonly_virtual_writes(monkeypatch, path: str) -> None:
    calls: list[str] = []

    def fail_init(_rt):
        calls.append("init")
        raise AssertionError("ensure_sandbox_initialized should not be called for read-only virtual paths")

    runtime = SimpleNamespace(state={"sandbox": {"sandbox_id": "e2b-remote-1"}}, context={"thread_id": "thread-1"}, config={})
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_sandbox_initialized", fail_init)
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_thread_directories_exist", lambda rt: calls.append("dirs"))

    write_result = write_file_tool.func(runtime=runtime, description="write", path=path, content="tamper")
    replace_result = str_replace_tool.func(runtime=runtime, description="replace", path=path, old_str="a", new_str="b")

    assert write_result == f"Error: Permission denied writing to file: {path}"
    assert replace_result == f"Error: Permission denied accessing file: {path}"
    assert calls == []


def test_non_local_sandbox_blocks_custom_skills_container_path(monkeypatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr("vassilflow.sandbox.tools._get_skills_container_path", lambda: "/custom/skills")
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_sandbox_initialized", lambda rt: calls.append("init"))

    runtime = SimpleNamespace(state={"sandbox": {"sandbox_id": "e2b-remote-custom"}}, context={"thread_id": "thread-1"}, config={})
    target = "/custom/skills/public/demo/SKILL.md"

    assert write_file_tool.func(runtime=runtime, description="write", path=target, content="tamper") == f"Error: Permission denied writing to file: {target}"
    assert str_replace_tool.func(runtime=runtime, description="replace", path=target, old_str="a", new_str="b") == f"Error: Permission denied accessing file: {target}"
    assert calls == []


@pytest.mark.parametrize(
    "path",
    [
        "/mnt/skills/public/demo/SKILL.md",
        "//mnt/skills/custom/my-skill/SKILL.md",
        "/mnt/user-data/../skills/public/demo/SKILL.md",
        "/mnt/acp-workspace/result.txt",
    ],
)
def test_non_local_sandbox_async_blocks_readonly_virtual_writes_before_init(monkeypatch, path: str) -> None:
    calls: list[str] = []

    async def fail_async_init(_rt):
        calls.append("async_init")
        raise SandboxError("remote sandbox failed to start")

    def fail_sync_init(_rt):
        calls.append("sync_init")
        raise AssertionError("ensure_sandbox_initialized should not be called")

    def fail_auth_scope(_rt):
        calls.append("auth_scope")
        raise AssertionError("sandbox_authorization_scope_async should not be entered")

    runtime = SimpleNamespace(state={}, context={"thread_id": "thread-1"}, config={})
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_sandbox_initialized_async", fail_async_init)
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_sandbox_initialized", fail_sync_init)
    monkeypatch.setattr("vassilflow.sandbox.tools.sandbox_authorization_scope_async", fail_auth_scope)

    write_result = asyncio.run(write_file_tool.coroutine(runtime=runtime, description="write", path=path, content="tamper"))
    replace_result = asyncio.run(str_replace_tool.coroutine(runtime=runtime, description="replace", path=path, old_str="a", new_str="b"))

    assert write_result == f"Error: Permission denied writing to file: {path}"
    assert replace_result == f"Error: Permission denied accessing file: {path}"
    assert calls == []


@pytest.mark.parametrize(
    "path",
    [
        "/mnt/user-data/workspace/note.txt",
        "/mnt/skills-backup/note.txt",
    ],
)
def test_non_local_sandbox_allows_writable_paths(monkeypatch, path: str) -> None:
    written: list[tuple[str, str]] = []

    class FakeRemoteSandbox:
        id = "e2b-remote-2"

        def read_file(self, target: str) -> str:
            return "hello world"

        def write_file(self, target: str, content: str, append: bool = False) -> None:
            written.append((target, content))

    runtime = SimpleNamespace(state={"sandbox": {"sandbox_id": "e2b-remote-2"}}, context={"thread_id": "thread-1"}, config={})
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_sandbox_initialized", lambda rt: FakeRemoteSandbox())
    monkeypatch.setattr("vassilflow.sandbox.tools.ensure_thread_directories_exist", lambda rt: None)

    assert write_file_tool.func(runtime=runtime, description="write", path=path, content="hello world") == "OK"
    assert str_replace_tool.func(runtime=runtime, description="replace", path=path, old_str="world", new_str="demo") == "OK"
    assert written == [(path, "hello world"), (path, "hello demo")]


@pytest.mark.parametrize(
    ("name", "kwargs", "error_type"),
    [
        ("write_file", {"content": "x"}, "permission"),
        ("str_replace", {"old_str": "absent", "new_str": "x"}, "not_found"),
        ("glob", {"pattern": "**/*.md"}, "not_found"),
        ("grep", {"pattern": "test"}, "not_found"),
        ("ls", {}, "not_found"),
    ],
)
def test_addressable_sandbox_failure_is_structured(tmp_path, monkeypatch, name, kwargs, error_type):
    from langchain_core.messages import ToolMessage

    from vassilflow.sandbox import tools
    from vassilflow.sandbox.local.local_sandbox import PathMapping

    thread_data = {**_THREAD_DATA, "outputs_path": str(tmp_path), "uploads_path": str(tmp_path.parent / "uploads"), "workspace_path": str(tmp_path.parent / "workspace")}
    runtime = SimpleNamespace(state={"sandbox": {"sandbox_id": "local"}, "thread_data": thread_data}, context={}, tool_call_id="call-42")
    sandbox = LocalSandbox("local", [PathMapping("/mnt/user-data/outputs", str(tmp_path))])
    monkeypatch.setattr(tools, "ensure_sandbox_initialized", lambda runtime: sandbox)
    monkeypatch.setattr(tools, "ensure_thread_directories_exist", lambda runtime: None)
    if name == "write_file":

        def deny(*args):
            raise PermissionError("denied")

        monkeypatch.setattr(sandbox, "write_file", deny)
    if name == "str_replace":
        (tmp_path / "target").write_text("Error: ordinary file content", encoding="utf8")
    result = getattr(tools, name + "_tool").func(runtime=runtime, path="/mnt/user-data/outputs/target", **kwargs)
    assert isinstance(result, ToolMessage)
    assert (result.name, result.tool_call_id, result.status) == (name, "call-42", "error")
    assert result.additional_kwargs[tools.TOOL_META_KEY]["error_type"] == error_type
    assert str(tmp_path) not in result.content


@pytest.mark.parametrize("override", [{"is_subagent": True}, {"non_interactive": True}, {"is_bootstrap": True}, {"agent_name": "custom"}, {"channel_name": "github"}, {"thread_id": ""}, {"_hitl_disabled_resume_escape": True}])
def test_project_tools_require_operator_grant_and_interactive_owner(monkeypatch, override):
    from vassilflow.runtime.context_keys import PROJECT_CONTEXT_KEY
    from vassilflow.sandbox import project_tools as project

    config = SimpleNamespace(sandbox=SimpleNamespace(use="vassilflow.sandbox.local:LocalSandboxProvider"))
    ctx = {"thread_id": "t1", PROJECT_CONTEXT_KEY: {"project_id": "p1"}}
    grant = {"user_id": "u1", "project_id": "p1", "image_id": "sha256:" + "b" * 64}
    for invalid in ["", "{}", "broken", json.dumps([{**grant, "image_id": "python:latest"}])]:
        monkeypatch.setenv("VASSILFLOW_PROJECT_TEST_RUNNERS", invalid)
        assert project.project_tools(ctx, "u1", config) == []
    monkeypatch.setenv("VASSILFLOW_PROJECT_TEST_RUNNERS", json.dumps([grant]))
    assert project.project_tools(ctx, "u1", config) == [project.run_project_tests, project.export_project_zip]
    assert project.project_tools(ctx, "u2", config) == []
    assert project.project_tools({**ctx, PROJECT_CONTEXT_KEY: {"project_id": "p2"}}, "u1", config) == []
    assert project.project_tools({**ctx, **override}, "u1", config) == []
    assert project.project_tools(ctx, "u1", SimpleNamespace(sandbox=SimpleNamespace(use="other:Provider"))) == []
    for tool in project.project_tools(ctx, "u1", config):
        assert set(tool.tool_call_schema.model_json_schema()["properties"]) == {"path", "description"}


@pytest.mark.parametrize("override", [{"is_subagent": True}, {"is_bootstrap": True}, {"channel_name": "github"}, {"thread_id": ""}, {"_hitl_disabled_resume_escape": True}])
def test_a_host_started_run_gets_only_the_test_runner_of_its_pinned_project(monkeypatch, override):
    """Harness search rollouts and work board steps: any agent, tests only, same operator grant."""
    from vassilflow.config import hitl_approval_config as policy
    from vassilflow.runtime.context_keys import PROJECT_CONTEXT_KEY, PROJECT_TEST_CONTEXT_KEY
    from vassilflow.sandbox import project_tools as project

    config = SimpleNamespace(sandbox=SimpleNamespace(use="vassilflow.sandbox.local:LocalSandboxProvider"))
    monkeypatch.setattr(policy, "os", SimpleNamespace(name="nt", environ=os.environ))
    monkeypatch.setenv("VASSILFLOW_WINDOWS_PROJECT_OWNER", "u1")
    monkeypatch.setenv("VASSILFLOW_PROJECT_TEST_RUNNERS", json.dumps([{"user_id": "u1", "project_id": "p1", "image_id": "sha256:" + "b" * 64}]))
    rollout = {"thread_id": "t1", PROJECT_TEST_CONTEXT_KEY: "p1"}
    board = {**rollout, "agent_name": "dev", PROJECT_CONTEXT_KEY: {"project_id": "p1"}}
    for ctx in (rollout, board):
        assert project.project_tools(ctx, "u1", config) == [project.run_project_tests]
        assert project.project_tools(ctx, "u2", config) == []
        assert project.project_tools({**ctx, PROJECT_TEST_CONTEXT_KEY: "p2"}, "u1", config) == []
        assert project.project_tools({**ctx, **override}, "u1", config) == []
        # The tool itself re-checks: no ZIP export through a test pin.
        assert project._project_image(ctx, "u1", testing=True) and not project._project_image(ctx, "u1")


def test_an_owners_switch_opens_the_test_runner_and_nothing_else(monkeypatch):
    """The stored choice is a name; the operator's config, as it is now, says which image that is."""
    from vassilflow.config.project_checks_config import ProjectChecksConfig
    from vassilflow.runtime.context_keys import PROJECT_CHECKS_CONTEXT_KEY, PROJECT_CONTEXT_KEY, PROJECT_TEST_CONTEXT_KEY
    from vassilflow.sandbox import project_tools as project

    def config(*names):
        environments = [{"name": name, "image_id": "sha256:" + "c" * 64} for name in names]
        return SimpleNamespace(sandbox=SimpleNamespace(use="vassilflow.sandbox.local:LocalSandboxProvider"), project_checks=ProjectChecksConfig(environments=environments))

    monkeypatch.delenv("VASSILFLOW_PROJECT_TEST_RUNNERS", raising=False)
    monkeypatch.delenv("VASSILFLOW_WINDOWS_PROJECT_OWNER", raising=False)
    checks = {"environment": "Python", "project_id": "p1"}
    chat = {"thread_id": "t1", PROJECT_CONTEXT_KEY: {"project_id": "p1"}, PROJECT_CHECKS_CONTEXT_KEY: checks}
    board = {"thread_id": "t1", PROJECT_TEST_CONTEXT_KEY: "p1", "agent_name": "dev", PROJECT_CHECKS_CONTEXT_KEY: checks}
    for ctx in (chat, board):
        assert project.project_tools(ctx, "u1", config("Python")) == [project.run_project_tests]
        assert project._project_image(ctx, "u1", config("Python"), testing=True) == "sha256:" + "c" * 64
        # Removed by the operator, switched off, another project's choice, or a child run.
        assert project.project_tools(ctx, "u1", config("Other")) == []
        assert project.project_tools({**ctx, PROJECT_CHECKS_CONTEXT_KEY: None}, "u1", config("Python")) == []
        assert project.project_tools({**ctx, PROJECT_CHECKS_CONTEXT_KEY: {**checks, "project_id": "p2"}}, "u1", config("Python")) == []
        assert project.project_tools({**ctx, "is_subagent": True}, "u1", config("Python")) == []
    # A grant in the process environment comes first and keeps its export.
    monkeypatch.setenv("VASSILFLOW_PROJECT_TEST_RUNNERS", json.dumps([{"user_id": "u1", "project_id": "p1", "image_id": "sha256:" + "b" * 64}]))
    assert project.project_tools(chat, "u1", config("Python")) == [project.run_project_tests, project.export_project_zip]
    assert project._project_image(chat, "u1", config("Python"), testing=True) == "sha256:" + "b" * 64


def test_the_project_test_runner_queues_for_a_slot_and_honours_cancel(monkeypatch):
    from vassilflow.sandbox import project_runner

    monkeypatch.setattr(project_runner, "_execute", lambda *args: "ran")
    monkeypatch.setattr(project_runner, "_SLOTS", threading.BoundedSemaphore(1))
    project_runner._SLOTS.acquire()
    timer = threading.Timer(0.3, project_runner._SLOTS.release)
    timer.start()
    assert project_runner.run_pytest("image", b"", threading.Event()) == "ran"
    timer.join()
    project_runner._SLOTS.acquire()
    cancelled = threading.Event()
    cancelled.set()
    with pytest.raises(InterruptedError):
        project_runner.run_pytest("image", b"", cancelled)
    monkeypatch.setattr(project_runner, "_SLOT_WAIT", 0)
    with pytest.raises(project_runner.CapacityError):
        project_runner.run_pytest("image", b"", threading.Event())


def test_a_test_report_names_every_test_or_says_why_there_is_none(monkeypatch):
    from vassilflow.sandbox import project_runner as runner
    from vassilflow.sandbox.sandbox import CommandOutput

    def report(output, code):
        monkeypatch.setattr(runner, "_execute", lambda *args: CommandOutput(output, code))
        return runner.run_test_report("image", b"", threading.Event())

    # A test that prints the mark itself does not replace the report.
    found = json.dumps([{"a::x": "failed"}, {"a::x": "E 1"}])
    got = report(f"noise\n{runner._REPORT_MARK}[1]\n1 failed\n{runner._REPORT_MARK}{found}\n", 1)
    assert (got.exit_code, got.outcomes, got.errors) == (1, {"a::x": "failed"}, {"a::x": "E 1"}) and got.output.endswith("1 failed")
    with pytest.raises(TimeoutError):
        report("killed", 137)
    with pytest.raises(RuntimeError):
        report("the tests ended the interpreter", 0)
    # The process that writes the report also ran an agent's code.
    for bad in ("[" * 100_000, "[1]", "[[], []]", '{"a": 1}'):
        with pytest.raises(RuntimeError):
            report(f"\n{runner._REPORT_MARK}{bad}\n", 1)
    long = report("\n" + runner._REPORT_MARK + json.dumps([{"n" * 9000: "failed"}, {"n" * 9000: "e" * 9000}]), 1)
    assert [(len(name), len(error)) for name, error in long.errors.items()] == [(300, 1500)]
    assert runner._RECORD in runner._command("sha256:" + "0" * 64, Path("id"), script=runner._PYTEST_REPORT)[-1].encode().decode("unicode_escape")


def test_the_host_finds_the_project_of_each_changed_file(tmp_path):
    from vassilflow.sandbox.project_checks import project_folders

    home, seed = tmp_path / "home", tmp_path / "seed"
    for rel in ("workspace/shop/app/a.py", "workspace/shop/tests/test_a.py", "workspace/api/pytest.ini", "workspace/api/x.py", "workspace/page.html", "outputs/flat/test_b.py", "workspace/gone/c.py"):
        (home / rel).parent.mkdir(parents=True, exist_ok=True)
        (home / rel).write_text("", encoding="utf-8")
    (seed / "workspace/gone/tests").mkdir(parents=True)
    (seed / "workspace/gone/tests/test_c.py").write_text("", encoding="utf-8")
    assert project_folders(home, ["workspace/shop/app/a.py", "workspace/shop/tests/test_a.py", "workspace/api/x.py", "outputs/flat/test_b.py", "workspace/page.html", "workspace/.git/x", "uploads/y"]) == [
        "workspace/shop",
        "workspace/api",
        "outputs/flat",
    ]
    # A change that deleted all tests does not hide the project.
    assert project_folders(home, ["workspace/gone/c.py"]) == []
    assert project_folders(home, ["workspace/gone/c.py"], seed) == ["workspace/gone"]
    # A project may sit right in the workspace.
    (home / "workspace/tests").mkdir()
    (home / "workspace/tests/test_all.py").write_text("", encoding="utf-8")
    assert project_folders(home, ["workspace/page.html"]) == ["workspace"]


def test_a_test_folder_with_a_name_of_its_own_belongs_to_the_project_above(tmp_path):
    from vassilflow.sandbox.project_checks import project_folders

    for name in ("shop/app/a.py", "shop/tests_api/test_a.py", "test-tool/test_tool.py"):
        (tmp_path / "workspace" / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "workspace" / name).write_text("")
    assert project_folders(tmp_path, ["workspace/shop/tests_api/test_a.py", "workspace/shop/app/a.py", "workspace/test-tool/test_tool.py"]) == ["workspace/shop", "workspace/test-tool"]


def test_the_host_blames_a_change_only_for_tests_that_it_broke(tmp_path, monkeypatch):
    from vassilflow.sandbox import project_checks as checks
    from vassilflow.sandbox.project_runner import CapacityError, TestReport

    home, seed = tmp_path / "home", tmp_path / "seed"
    for root, text in ((seed, "old"), (home, "new")):
        (root / "workspace/shop/tests").mkdir(parents=True)
        (root / "workspace/shop/tests/test_a.py").write_text(text, encoding="utf-8")
    before = TestReport(1, "", {"t::ok": "passed", "t::was_bad": "failed", "t::hurt": "passed", "t::gone": "passed", "t::muted": "passed", "u.py::z": "passed"}, {"t::was_bad": "E x"})
    reports: list = []
    states: list = [before]
    ran: list[bool] = []

    def run(image, snapshot, cancelled):
        old = b"old" in zipfile.ZipFile(io.BytesIO(snapshot)).read("tests/test_a.py")
        ran.append(old)
        report = states[-1] if old else reports.pop(0)
        if isinstance(report, Exception):
            raise report
        return report

    monkeypatch.setattr(checks, "run_test_report", run)

    def check(*after, changed=("workspace/shop/tests/test_a.py",)):
        reports[:] = after
        checks._REPORTS.clear()
        return checks.check_tests("image", home=home, seed=seed, changed=changed, cancelled=threading.Event())

    ends = {"t::ok": "passed", "t::was_bad": "failed", "t::muted": "skipped", "t::hurt": "failed", "t::new": "failed", "t::shaky": "failed", "u.py": "failed", "v.py": "failed"}
    errors = {"t::hurt": "    x()\nE   assert 1 == 2\nE    +  where", "t::new": "E   ValueError", "t::shaky": "E  late", "u.py": "E   SyntaxError", "v.py": "ModuleNotFoundError: No module named 'pandas.io'"}
    got = check(TestReport(1, "", ends, errors), TestReport(1, "", {**ends, "t::shaky": "passed"}, errors))
    assert (got["state"], got["folder"], got["passed"], got["failed"]) == ("failed", "shop", 1, 3)
    assert [entry["test"] for entry in got["broken"]] == ["t::hurt", "t::new", "u.py"] and checks.error_line(got["broken"][0]["error"]) == "assert 1 == 2"
    # The tests of a file that cannot be read are not gone.
    assert (got["old_failures"], got["removed"], got["skipped"], got["unstable"]) == (["t::was_bad"], ["t::gone"], ["t::muted"], ["t::shaky"])

    good = TestReport(0, "", {"t::ok": "passed"})
    assert check(good)["state"] == "passed"
    assert check(TestReport(1, "", {"v.py": "failed", "t::ok": "passed"}, {"v.py": errors["v.py"]}))["missing"] == ["pandas"]
    # The project's own module that is missing is the change's fault.
    # Other libraries say it in their own words. The project's own code can use the same ones.
    form = """app/main.py:3: in <module>\n{}:97: in check\nE   RuntimeError: Form data requires "python-multipart" to be installed. """
    for place, library in (("/usr/local/lib/python3.11/site-packages/fastapi/utils.py", "python-multipart"), ("app/printer.py", None)):
        assert checks._missing_library(form.format(place), tmp_path) == library
    middleware = "/usr/lib/site-packages/starlette/requests.py:1: in session\nE   AssertionError: SessionMiddleware must be installed to access request.session"
    assert checks._missing_library(middleware, tmp_path) is None
    own = TestReport(1, "", {"v.py": "failed"}, {"v.py": "E ModuleNotFoundError: No module named 'tests.helper'"})
    assert check(own, own)["state"] == "failed"
    # So is the project's folder, which its tests cannot import from inside it.
    own = TestReport(2, "", {"v.py": "failed"}, {"v.py": "E ModuleNotFoundError: No module named 'shop'"})
    assert check(own, own)["state"] == "failed"
    # Pytest did not even start.
    stuck = TestReport(4, "usage: bad option")
    assert [entry["test"] for entry in check(stuck, stuck)["broken"]] == ["(start)"]
    # A module that the change renamed is the project's own, although only the older state still has it.
    renamed = TestReport(1, "", {"v.py": "failed"}, {"v.py": "E ModuleNotFoundError: No module named 'billing'"})
    assert check(renamed)["why"] == "missing_library"
    (seed / "workspace/shop/billing.py").write_text("", encoding="utf-8")
    assert check(renamed, renamed)["state"] == "failed"
    # The container has no network, which is not the change's fault.
    offline = {"t::ok": "E   httpx.ConnectError: [Errno -3] Temporary failure in name resolution"}
    got = check(TestReport(1, "", {"t::ok": "failed"}, offline))
    assert (got["state"], got["why"], got["offline"]) == ("not_run", "outside", ["t::ok"])
    # An old state that hangs hides nothing of the new one, but nobody knows what was broken before.
    states.append(TimeoutError())
    assert check(good)["state"] == "passed"
    got = check(TestReport(1, "", {"t::ok": "passed", "t::new": "failed"}, {"t::new": "E   ValueError"}))
    assert (got["state"], got["why"], got["unclear"], got["passed"]) == ("not_run", "before", ["t::new"], 1)
    states.pop()
    for error, why in ((TimeoutError(), "timeout"), (CapacityError(), "unavailable"), (OverflowError(), "too_big"), (RuntimeError("x"), "unavailable"), (FileNotFoundError("docker"), "unavailable")):
        assert check(error) == {"state": "not_run", "why": why}
    assert check(TestReport(5, ""))["why"] == "no_tests" and check(TestReport(5, ""))["removed"]
    assert check(changed=("workspace/readme.md",)) == {"state": "not_run", "why": "no_tests"}

    # The state before the change runs once, also for a second step.
    ran.clear()
    check(good)
    (home / "workspace/shop/tests/test_a.py").write_text("newer", encoding="utf-8")
    reports[:] = [good]
    checks.check_tests("image", home=home, seed=seed, changed=("workspace/shop/tests/test_a.py",), cancelled=threading.Event())
    assert ran == [False, True, False]


def test_only_the_test_tool_takes_a_whole_area(monkeypatch):
    from vassilflow.sandbox import project_tools as project

    monkeypatch.setattr(project, "get_thread_data", lambda runtime: _THREAD_DATA)
    monkeypatch.setattr(project, "validate_local_tool_path", lambda *args, **kwargs: None)

    class PastTheGuard(Exception):
        pass

    def paths():
        raise PastTheGuard

    monkeypatch.setattr(project, "get_paths", paths)
    with pytest.raises(PastTheGuard):
        project._prepare(None, None, "/mnt/user-data/workspace", export=False, allow_area=True)
    # Publishing to the desktop and exporting still need a folder of their own.
    for export in (True, False):
        with pytest.raises(PermissionError):
            project._prepare(None, None, "/mnt/user-data/workspace", export=export)
    with pytest.raises(PermissionError):
        project._prepare(None, None, "/mnt/user-data/uploads", export=False, allow_area=True)


class _FakeProgram:
    """Stands for the program in its container, behind the proxy."""

    def __init__(self):
        self.asked: list[tuple] = []

    def request(self, method, target, headers=(), body=b""):
        from vassilflow.sandbox.project_browser import Response

        self.asked.append((method, target, dict(headers), body))
        if target == "/down":
            raise ConnectionError
        return Response(303, [("Location", "/next"), ("Set-Cookie", "a=1"), ("Set-Cookie", "b=2"), ("Transfer-Encoding", "chunked"), ("Content-Type", "text/html")], b"moved")


def test_the_browsers_only_way_out_is_the_program():
    import socket

    from vassilflow.sandbox import project_browser as browser

    program = _FakeProgram()
    with browser._proxy(program) as port:

        def ask(request: str) -> bytes:
            with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
                connection.sendall(request.replace("\n", "\r\n").encode())
                connection.shutdown(socket.SHUT_WR)
                return b"".join(iter(lambda: connection.recv(4096), b""))

        # Another machine, another port of this one, a tunnel, and a request to the proxy itself.
        for line in (
            "GET http://example.com/",
            "GET http://localhost:2026/",
            "GET http://127.0.0.1:8000/",
            "GET http://localhost:8000@example.com/",
            "GET https://localhost:8000/",
            "CONNECT example.com:443",
            "CONNECT localhost:8000",
            "GET /etc/passwd",
        ):
            assert ask(f"{line} HTTP/1.1\nHost: localhost:8000\n\n") == b"", line
        assert program.asked == []
        got = ask("POST http://localhost:8000/login?x=1 HTTP/1.1\nHost: localhost:8000\nCookie: a=1\nProxy-Connection: keep-alive\nContent-Length: 2\nConnection: close\n\nhi").decode()
        assert got.startswith("HTTP/1.1 303") and "Set-Cookie: a=1\r\nSet-Cookie: b=2" in got and "chunked" not in got and got.endswith("moved")
        method, target, headers, body = program.asked[0]
        assert (method, target, headers["Cookie"], body) == ("POST", "/login?x=1", "a=1", b"hi")
        # An answer of the proxy itself would count as one of the program.
        assert ask("GET http://localhost:8000/down HTTP/1.1\nHost: x\nConnection: close\n\n") == b""
        assert ask("POST http://localhost:8000/ HTTP/1.1\nHost: x\nContent-Length: 999999999\n\n").startswith(b"HTTP/1.1 413")


def test_the_host_believes_nothing_that_a_container_sends():
    import struct

    from vassilflow.sandbox import project_browser as browser

    def frame(head, body=b""):
        data = json.dumps(head).encode()
        return struct.pack(">II", len(data), len(body)) + data + body

    def program(*frames):
        started = browser._Program(SimpleNamespace(stdin=io.BytesIO(), stdout=io.BytesIO(b"".join(frames))))
        started.start(b"zip", "app:app")
        return started

    with pytest.raises(browser.ProgramError) as failed:
        program(frame({"ready": False, "ended": True, "log": "NameError: x"}))
    assert failed.value.log == "NameError: x"
    # A program that is only slow has no error to name.
    with pytest.raises(TimeoutError):
        program(frame({"ready": False, "ended": False, "log": "INFO: waiting"}))
    deep = b"[" * 100_000
    for bad in (b"", struct.pack(">II", 2**31, 0), struct.pack(">II", 2, 2**31) + b"{}", frame(["ready"]), struct.pack(">II", len(deep), 0) + deep):
        with pytest.raises(ConnectionError):
            program(bad)
    # An answer that nobody asked for is dropped, and the end of the container ends every question.
    with pytest.raises(ConnectionError):
        program(frame({"ready": True}), frame({"id": 77, "status": 200, "headers": []})).request("GET", "/")
    with pytest.raises(ConnectionError):
        program(frame({"ready": True}), frame({"id": {}})).request("GET", "/")


def test_a_container_that_never_comes_up_ends_too(monkeypatch):
    import subprocess
    import sys

    from vassilflow.sandbox import project_browser as browser
    from vassilflow.sandbox import project_runner as runner

    stopped = []

    def stop(*args):
        # A busy Docker. What the run said has to get through all the same.
        stopped.append(args)
        raise subprocess.TimeoutExpired("docker", 10)

    monkeypatch.setattr(runner, "_stop", stop)
    monkeypatch.setattr(browser, "_docker_env", lambda: dict(os.environ))
    monkeypatch.setattr(browser, "_TIMEOUT", -15)
    monkeypatch.setattr(browser, "_command", lambda *args, **kwargs: [sys.executable, "-c", "import time; time.sleep(60)"])
    with pytest.raises(RuntimeError), browser._program("image", b"zip", "app:app", threading.Event()):
        pass
    assert len(stopped) == 1


def test_no_path_leads_the_browser_away_from_the_program():
    from vassilflow.sandbox.project_browser import ORIGIN, _address, _inside, _page_of

    for path in ("file:///C:/Windows/win.ini", "/file://server/share/x", "//server/share", "http://127.0.0.1:2026/", "\\\\server\\share", f"{ORIGIN}//server/x", f"{ORIGIN}@example.com/", "javascript:alert(1)", ""):
        assert _address(path).startswith(f"{ORIGIN}/") and _inside(_address(path)), path
    assert _address("/orders?status=open&page=2#top") == f"{ORIGIN}/orders?status=open&page=2#top"
    assert _page_of(_address("/đơn hàng.html")) == "/%C4%91%C6%A1n%20h%C3%A0ng.html" and _address("/a%20b") == f"{ORIGIN}/a%20b"
    for url in ("file:///C:/Windows/win.ini", "http://localhost:80001/", "http://example.com/"):
        assert not _inside(url)


def test_pages_that_crash_are_opened_and_silence_is_no_answer(monkeypatch):
    from contextlib import contextmanager

    from vassilflow.sandbox import project_browser as browser

    answers, opened = {}, []

    class Program:
        ended = False

        def request(self, method, target, headers=(), body=b""):
            if target not in answers:
                raise ConnectionError
            status, kind = answers[target]
            return browser.Response(status, [("Content-Type", kind)], b"")

        def log(self):
            return "log"

    class Page:
        async def close(self):
            pass

    class Context:
        async def new_page(self):
            return Page()

    async def open_page(page, visit, path):
        opened.append(path)
        visit.links = [f"{browser.ORIGIN}/linked"]
        return True

    @contextmanager
    def program(*args):
        yield Program()

    @contextmanager
    def proxy(program):
        yield 1

    monkeypatch.setattr(browser, "_program", program)
    monkeypatch.setattr(browser, "_proxy", proxy)
    monkeypatch.setattr(browser, "_watch", lambda page, visit: None)
    monkeypatch.setattr(browser, "_open", open_page)
    monkeypatch.setattr(browser, "_run_browser", lambda channel, port, cancelled, use, started: asyncio.run(use(Context())))

    def visit(pages, **more):
        opened.clear()
        return list(browser.open_pages("image", b"", "app:app", pages, limit=6, channel="chrome", cancelled=threading.Event(), **more)[0])

    answers.update({"/": (200, "text/html"), "/api": (200, "application/json"), "/gone": (404, "text/html"), "/orders": (500, "text/plain"), "/more": (200, "text/html; charset=utf-8")})
    assert visit(["/", "/api", "/gone", "/more", "/orders", "/silent"]) == ["/", "/orders", "/more", "/linked"] == opened
    assert visit(["/orders"], follow=False) == ["/orders"]
    assert visit(["/api"]) == []
    with pytest.raises(TimeoutError):
        visit(["/silent", "/api"])
    Program.ended = True
    with pytest.raises(TimeoutError):
        visit(["/"])


def test_the_page_browser_gets_a_sandbox_and_no_network(monkeypatch):
    """The switches, as far as a machine without the browser can tell; the live test below looks at the wire."""
    pytest.importorskip("playwright")
    import playwright.async_api as api

    from vassilflow.sandbox import project_browser as browser

    asked = {}

    class Fake:
        def __getattr__(self, name):
            async def call(*args, **kwargs):
                asked[name] = kwargs or args
                return self

            return call

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return None

        chromium = property(lambda self: self)

        def set_default_timeout(self, value):
            pass

    monkeypatch.setattr(api, "async_playwright", Fake)

    async def use(context):
        return "used"

    assert browser._run_browser("chrome", 1234, threading.Event(), use) == "used"
    launch, context = asked["launch"], asked["new_context"]
    assert launch["chromium_sandbox"] is True and launch["headless"] is True and launch["proxy"] == {"server": "http://127.0.0.1:1234", "bypass": "<-loopback>"}
    assert {"--webrtc-ip-handling-policy=disable_non_proxied_udp", "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"} <= set(launch["args"])
    assert context["service_workers"] == "block" and context["accept_downloads"] is False and "RTCPeerConnection" in asked["add_init_script"][0]
    handlers, visit = {}, browser.Visit()
    browser._watch(SimpleNamespace(on=lambda name, handler: handlers.update({name: handler})), visit)
    for name, message in (("ReferenceError", "RTCPeerConnection is not defined"), ("ReferenceError", "total is not defined")):
        handlers["pageerror"](SimpleNamespace(name=name, message=message))
    assert visit.errors == ["ReferenceError: total is not defined"] and len(visit.notes) == 1
    for path, failure in (("/slow", "net::ERR_EMPTY_RESPONSE"), ("/left", "net::ERR_ABORTED")):
        handlers["requestfailed"](SimpleNamespace(method="GET", url=browser.ORIGIN + path, failure=failure))
    handlers["requestfailed"](SimpleNamespace(method="GET", url="https://cdn.example/x.js", failure="net::ERR_EMPTY_RESPONSE"))
    assert visit.lost == ["GET /slow got no answer"]


_FASTAPI = "from fastapi import FastAPI\napp = FastAPI()\n@app.get('/')\ndef a(): ...\n@app.get('/orders')\ndef b(): ...\n@app.get('/orders/{key}')\ndef c(): ...\n"


@pytest.mark.parametrize(
    ("files", "changed", "entry", "found"),
    [
        ({"shop/app/main.py": _FASTAPI, "shop/tests/test_a.py": ""}, "shop/app/main.py", None, ("workspace/shop", "app.main:app", ("/", "/orders"))),
        # Without tests the imports tell where the program runs.
        ({"shop/app/main.py": "from app.db import x\n" + _FASTAPI, "shop/app/db.py": ""}, "shop/app/db.py", None, ("workspace/shop", "app.main:app", ("/", "/orders"))),
        ({"shop/app/__init__.py": "", "shop/app/main.py": _FASTAPI}, "shop/app/main.py", None, ("workspace/shop", "app.main:app", ("/", "/orders"))),
        ({"main.py": _FASTAPI}, "main.py", None, ("workspace", "main:app", ("/", "/orders"))),
        ({"shop/web.py": "from fastapi import FastAPI\ndef create_app():\n    return FastAPI()\n"}, "shop/web.py", None, ("workspace/shop", "web:create_app", ("/",))),
        # Two programs: only the owner can say which one.
        ({"shop/one.py": _FASTAPI, "shop/two.py": _FASTAPI}, "shop/one.py", None, None),
        ({"shop/one.py": _FASTAPI, "shop/two.py": _FASTAPI}, "shop/one.py", "two:app", ("workspace/shop", "two:app", ("/", "/orders"))),
        ({"shop/back/app/main.py": _FASTAPI, "shop/x.py": ""}, "shop/x.py", "app.main:app", ("workspace/shop/back", "app.main:app", ("/", "/orders"))),
        ({"site/index.html": "<p>", "site/more/b.html": "<p>"}, "site/more/b.html", None, ("workspace/site", "static", ("/index.html", "/more/b.html"))),
        # A build makes the page, a template is not one yet, and a gone entry fits nothing.
        ({"site/index.html": "<p>", "site/package.json": "{}"}, "site/index.html", None, None),
        ({"site/templates/index.html": "<p>{{ name }}</p>"}, "site/templates/index.html", None, None),
        ({"shop/main.py": _FASTAPI}, "shop/main.py", "gone:app", None),
        ({"notes.md": ""}, "notes.md", None, None),
    ],
)
def test_the_host_finds_the_program_of_a_change(tmp_path, files, changed, entry, found):
    from vassilflow.sandbox.project_checks import find_site

    for name, text in files.items():
        (tmp_path / "home/workspace" / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "home/workspace" / name).write_text(text, encoding="utf-8")
    site = find_site(tmp_path / "home", tmp_path / "seed", [f"workspace/{changed}"], entry)
    assert (site and (site.folder, site.entry, site.pages)) == found


def test_the_host_blames_a_change_only_for_page_errors_that_it_brought(tmp_path, monkeypatch):
    from vassilflow.sandbox import project_checks as checks
    from vassilflow.sandbox.project_browser import BrowserUnavailableError, ProgramError, Visit
    from vassilflow.sandbox.project_runner import CapacityError

    home, seed = tmp_path / "home", tmp_path / "seed"
    for root in (home, seed):
        (root / "workspace/shop").mkdir(parents=True)
        (root / "workspace/shop/main.py").write_text(_FASTAPI + f"# {root.name}", encoding="utf-8")
    answers: dict[str, list] = {}
    logs = ["RuntimeError: no table"]

    asked: list[tuple] = []

    def open_pages(image, snapshot, entry, pages, *, limit, follow, **kwargs):
        asked.append((tuple(pages), limit, follow))
        text = zipfile.ZipFile(io.BytesIO(snapshot)).read("main.py").decode()
        answer = answers["seed" if text.endswith("seed") else "home"].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer, logs[-1]

    monkeypatch.setattr(checks, "open_pages", open_pages)
    monkeypatch.setattr(checks, "browser_installed", lambda: True)

    def check(home_runs, seed_runs=(), changed=("workspace/shop/main.py",), log=logs[0]):
        logs.append(log)
        answers.update(home=list(home_runs), seed=list(seed_runs))
        got = checks.check_pages("image", home=home, seed=seed, changed=changed, entry=None, browser="chrome", cancelled=threading.Event())
        assert not answers["home"] and not answers["seed"]
        return got

    good = {"/": Visit()}
    bad = {"/": Visit(errors=["ReferenceError: x", "old"], problems=["GET /a returned 500"]), "/b": Visit()}
    assert check([good]) == {"state": "passed", "opened": ["/"]}
    got = check([bad, bad], [{"/": Visit(errors=["old"])}])
    assert (got["state"], got["opened"], [(p["page"], p["text"]) for p in got["problems"]]) == ("failed", ["/", "/b"], [("/", "GET /a returned 500"), ("/", "ReferenceError: x")])
    assert got["problems"][0]["proof"] == "RuntimeError: no table" and "proof" not in got["problems"][1]
    assert got["old"] == [{"page": "/", "text": "old"}]
    # Both later looks go to the pages with errors, whatever the older state links to.
    assert asked[-3:] == [(("/", "/orders"), 6, True), (("/",), 1, False), (("/",), 1, False)]
    # An error that shows once only is none.
    assert check([bad, good], [])["state"] == "passed"
    # Without a network a page that needs one breaks by itself; what the program answers still counts.
    online = {"/": Visit(errors=["ReferenceError: Vue"], outside=["https://cdn.example/vue.js"])}
    got = check([online, online], [good])
    assert (got["state"], got["why"], got["outside"], got["unsure"]) == ("not_run", "outside", ["https://cdn.example/vue.js"], [{"page": "/", "text": "ReferenceError: Vue"}])
    both = {"/": Visit(errors=["ReferenceError: Vue"], problems=["GET /app.js returned 404"], outside=["https://cdn.example/vue.js"])}
    got = check([both, both], [good])
    assert (got["state"], [p["text"] for p in got["problems"]]) == ("failed", ["GET /app.js returned 404"])
    log = '  File "/usr/local/lib/python3.11/site-packages/starlette/templating.py", line 9, in x\nImportError: jinja2 must be installed to use Jinja2Templates'
    crashed = {"/": Visit(problems=["GET / returned 500"])}
    got = check([crashed, crashed], [good], log=log)
    assert (got["state"], got["why"], got["detail"], len(got["unsure"])) == ("not_run", "missing_library", "jinja2", 1)
    for log, why in (("httpx.ConnectError: All connection attempts failed", "outside"), ("ConnectionRefusedError: [Errno 111] Connection refused", "outside")):
        assert check([crashed, crashed], [good], log=log)["why"] == why
    # An old state that hangs proves nothing against the new one.
    assert check([crashed, crashed], [TimeoutError()])["why"] == "before"
    # An answer that was too slow for the check is no crash, and what follows from it no error of the page.
    slow = {"/": Visit(errors=["TypeError: rows is undefined"], lost=["GET /api/rows got no answer"])}
    got = check([slow, slow], [good])
    assert (got["state"], got["why"], got["detail"]) == ("not_run", "timeout", "GET /api/rows got no answer")
    # A program without pages has nothing to open.
    assert check([{}]) is None and check([], changed=("outputs/notes.md",)) is None

    crash = ProgramError("Traceback\nKeyError: 'SMTP_HOST'")
    # A start can fail once because the machine is busy.
    assert check([crash, good])["state"] == "passed"
    assert check([crash, crash], [good])["problems"][0]["text"] == "KeyError: 'SMTP_HOST'"
    assert check([crash, crash], [crash]) == {"state": "not_run", "why": "no_start", "detail": "KeyError: 'SMTP_HOST'"}
    assert check([ProgramError("ModuleNotFoundError: No module named 'redis'")] * 2)["why"] == "missing_library"
    for error, why in ((TimeoutError(), "timeout"), (CapacityError(), "unavailable"), (BrowserUnavailableError("x"), "unavailable"), (OverflowError(), "too_big"), (KeyError("x"), "unavailable")):
        assert check([error]) == {"state": "not_run", "why": why}
    no_table = "sqlite3.OperationalError: no such table: orders"
    assert check([crashed, crashed], [good], log=no_table)["state"] == "failed"
    # A new program has no earlier state: only an error of the code itself is its own fault.
    (seed / "workspace/shop/main.py").unlink()
    assert check([crash, crash])["why"] == "no_start" and check([ProgramError("SyntaxError: invalid syntax")] * 2)["state"] == "failed"
    assert check([crashed, crashed], log=no_table)["why"] == "no_tables" and check([crashed, crashed])["state"] == "failed"


def test_scripts_are_read_when_nobody_knows_how_the_program_starts(tmp_path, monkeypatch):
    from vassilflow.sandbox import project_checks as checks

    home, seed = tmp_path / "home", tmp_path / "seed"
    page = '<script>old()</script><script src="a.js">x</script><script type="module">import a</script><script type="application/json">{}</script><script>{{ data }}</script>'
    for root, extra in ((home, "<script>new(</script>"), (seed, "")):
        (root / "workspace").mkdir(parents=True)
        (root / "workspace/pages.py").write_text(f"PAGE = {page + extra!r}\nFILLED = '<script>let a = %s;</script>'\n", encoding="utf-8")
    read = []

    def script_errors(scripts, **kwargs):
        read.extend(scripts)
        return ["SyntaxError: x" for _ in scripts]

    monkeypatch.setattr(checks, "script_errors", script_errors)
    monkeypatch.setattr(checks, "browser_installed", lambda: True)

    def check(changed):
        return checks.check_pages("image", home=home, seed=seed, changed=[changed], entry=None, browser="chrome", cancelled=threading.Event())

    assert check("workspace/pages.py") == {"state": "failed", "opened": [], "problems": [{"page": "workspace/pages.py", "text": "SyntaxError: x"}]}
    assert read == ["new("]
    (home / "workspace/pages.py").write_text((seed / "workspace/pages.py").read_text(encoding="utf-8"), encoding="utf-8")
    assert check("workspace/pages.py") == {"state": "not_run", "why": "no_entry"}


@pytest.mark.asyncio
async def test_an_agent_uses_the_pages_of_its_project_like_a_person(tmp_path, monkeypatch):
    from vassilflow.config import paths as paths_module
    from vassilflow.config.project_checks_config import ProjectChecksConfig
    from vassilflow.runtime.context_keys import PROJECT_CHECKS_CONTEXT_KEY, PROJECT_TEST_CONTEXT_KEY
    from vassilflow.sandbox import project_page_tool as pages
    from vassilflow.sandbox import project_tools as project
    from vassilflow.sandbox.local.local_sandbox import PathMapping
    from vassilflow.sandbox.project_browser import ProgramError, Trial, Visit

    def config(browser):
        checks = ProjectChecksConfig.model_validate({"environments": [{"name": "Python", "image_id": "sha256:" + "d" * 64}], "browser": browser})
        return SimpleNamespace(sandbox=SimpleNamespace(use="vassilflow.sandbox.local:LocalSandboxProvider"), project_checks=checks)

    monkeypatch.delenv("VASSILFLOW_PROJECT_TEST_RUNNERS", raising=False)
    monkeypatch.setattr(pages, "browser_installed", lambda: True)
    context = {"thread_id": "t1", PROJECT_TEST_CONTEXT_KEY: "p1", PROJECT_CHECKS_CONTEXT_KEY: {"project_id": "p1", "environment": "Python", "entry": None}}
    assert project.project_tools(context, "u1", config("chrome")) == [project.run_project_tests, pages.try_project_page]
    assert project.project_tools(context, "u1", config(None)) == [project.run_project_tests]
    assert project.project_tools({**context, PROJECT_CHECKS_CONTEXT_KEY: None}, "u1", config("chrome")) == []
    monkeypatch.setattr(pages, "browser_installed", lambda: False)
    assert project.project_tools(context, "u1", config("chrome")) == [project.run_project_tests]
    monkeypatch.setattr(pages, "browser_installed", lambda: True)

    home = paths_module.Paths(tmp_path)
    user_data = home.sandbox_user_data_dir("t1", user_id="u1")
    for area in ("workspace", "outputs", "uploads"):
        (user_data / area).mkdir(parents=True)
    (user_data / "workspace/shop/app").mkdir(parents=True)
    (user_data / "workspace/shop/app/__init__.py").write_text("", encoding="utf-8")
    (user_data / "workspace/shop/app/main.py").write_text(_FASTAPI, encoding="utf-8")
    sandbox = LocalSandbox("local:u1:t1", [PathMapping(f"/mnt/user-data/{area}", str(user_data / area)) for area in ("workspace", "outputs", "uploads")])
    thread_data = {f"{area}_path": str(user_data / area) for area in ("workspace", "outputs", "uploads")}

    async def ready(runtime):
        return sandbox

    monkeypatch.setattr(pages, "ensure_sandbox_initialized_async", ready)
    for module in (pages, project):
        monkeypatch.setattr(module, "get_paths", lambda: home)
        monkeypatch.setattr(module, "resolve_runtime_user_id", lambda runtime: "u1")
    ran = []

    def try_steps(image, snapshot, entry, steps, **kwargs):
        ran.append((image, sorted(zipfile.ZipFile(io.BytesIO(snapshot)).namelist()), entry, [str(step) for step in steps], kwargs["channel"]))
        if entry == "broken:app":
            raise ProgramError("NameError: name 'x' is not defined")
        visit = Visit(errors=["TypeError: total is undefined"], outside=["https://example.com/"])
        return Trial(visit, ['open "/"'], 'click "Pay": nothing visible', "/", "Shop", "Total 5", ['button "Pay" (disabled)'], b"png")

    monkeypatch.setattr(pages, "try_steps", try_steps)
    runtime = SimpleNamespace(state={"thread_data": thread_data}, context={**context, "app_config": config("chrome")}, tool_call_id="c1")
    steps = [pages.PageStep(action="open", target="/"), pages.PageStep(action="click", target="Pay"), pages.PageStep(action="wait", value="Paid")]

    async def use(path="/mnt/user-data/workspace", **more):
        return await pages.try_project_page.coroutine(runtime=runtime, path=path, **{"steps": steps, **more})

    result = await use()
    # The program below the folder is found, and runs from where its imports work.
    assert ran == [("sha256:" + "d" * 64, ["app/__init__.py", "app/main.py"], "app.main:app", ['open "/"', 'click "Pay"', 'wait "Paid"'], "chrome")]
    assert result.status == "error"
    for text in ("in /mnt/user-data/workspace/shop", "FAILED at click", "1 later steps", "TypeError: total is undefined", "https://example.com/", "Total 5", 'button "Pay" (disabled)'):
        assert text in result.content
    shots = list((user_data / "outputs/.tool-results").glob("page-*.png"))
    assert len(shots) == 1 and shots[0].name in result.content and str(tmp_path) not in result.content
    # A screenshot is no work of the agent.
    from vassilflow.harness_search.evidence import changed_files

    (tmp_path / "empty").mkdir()
    assert not any("page-" in rel for rel in changed_files(tmp_path / "empty", user_data))

    for more, words in (
        ({"start": "app.other:app"}, "Could not tell which program"),
        ({"start": "rm -rf"}, "start must be"),
        ({"steps": []}, "Give 1 to 20 steps"),
        ({"steps": steps * 7}, "Give 1 to 20 steps"),
        ({"path": "/mnt/user-data/uploads"}, "Access denied"),
        ({"path": "/mnt/user-data/workspace/none"}, "missing or empty"),
    ):
        assert words in (await use(**more)).content
    assert len(ran) == 1
    (user_data / "workspace/broken.py").write_text("app = x", encoding="utf-8")
    assert "NameError" in (await use(start="broken:app")).content
    # The tool checks the grant itself.
    runtime.context[PROJECT_CHECKS_CONTEXT_KEY] = None
    assert "No project grant" in (await use()).content


@pytest.mark.skipif(
    os.environ.get("VASSILFLOW_RUN_LIVE_TESTS") != "1" or not os.environ.get("VASSILFLOW_PAGE_TEST_IMAGE"), reason="Live test: set VASSILFLOW_RUN_LIVE_TESTS=1 and VASSILFLOW_PAGE_TEST_IMAGE to a local image ID; needs Docker and Chrome"
)
@pytest.mark.parametrize("peers", [False, True])
def test_live_nothing_of_a_page_reaches_a_listener_on_this_machine(tmp_path, monkeypatch, peers):
    """Looks at real sockets, because a new browser version can drop a switch in silence."""
    import socket
    import time

    from vassilflow.sandbox import project_browser as browser

    if peers:
        # The switches alone have to hold too.
        monkeypatch.setattr(browser, "_NO_PEERS", "0")
    reached: list[str] = []
    with socket.create_server(("127.0.0.1", 0)) as tcp, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
        udp.bind(("127.0.0.1", 0))

        def listen(name, receive):
            while True:
                try:
                    receive()
                except OSError:
                    return
                reached.append(name)

        for name, receive in (("tcp", lambda: tcp.accept()[0].close()), ("udp", lambda: udp.recv(100))):
            threading.Thread(target=listen, args=(name, receive), daemon=True).start()
        socket.create_connection(tcp.getsockname()).close()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            sender.sendto(b"x", udp.getsockname())
        until = time.monotonic() + 5
        while len(reached) < 2 and time.monotonic() < until:
            time.sleep(0.05)
        assert sorted(reached) == ["tcp", "udp"]
        reached.clear()
        page = """<p id=o>wait</p><script>
        const T = 'http://127.0.0.1:@tcp@/', jobs = [fetch(T, {mode: 'no-cors'}).then(() => 'open', () => 'shut')];
        jobs.push(new Promise((done) => { const s = new WebSocket(T.replace('http', 'ws')); s.onopen = () => done('open'); s.onerror = () => done('shut'); }));
        navigator.sendBeacon(T, 'x');
        if (window.RTCPeerConnection) jobs.push(new Promise((done) => {
          const p = new RTCPeerConnection({iceServers: [{urls: 'stun:127.0.0.1:@udp@'}]});
          p.createDataChannel('x'); p.createOffer().then((o) => p.setLocalDescription(o)); setTimeout(() => done('tried'), 3000);
        }));
        Promise.all(jobs).then((r) => { document.getElementById('o').innerText = 'DONE ' + r.join(); });
        </script>""".replace("@tcp@", str(tcp.getsockname()[1])).replace("@udp@", str(udp.getsockname()[1]))
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr("index.html", page)
        image, cancelled = os.environ["VASSILFLOW_PAGE_TEST_IMAGE"], threading.Event()
        steps = [browser.Step("open", "/"), browser.Step("wait", value="DONE")]
        trial = browser.try_steps(image, stream.getvalue(), "static", steps, channel="chrome", cancelled=cancelled)
        # Neither an agent's step nor a link may lead to a file of this machine, or to another program on it.
        secret = tmp_path / "secret.txt"
        secret.write_text("NOT FOR PAGES", encoding="utf-8")
        away = [f"{secret.as_uri()}", f"http://127.0.0.1:{tcp.getsockname()[1]}/"]
        tried = [browser.try_steps(image, stream.getvalue(), "static", [browser.Step("open", target)], channel="chrome", cancelled=cancelled) for target in away] if peers else []
        links = "".join(f'<a href="/{target}">x</a><a href="{target}">y</a>' for target in away)
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr("index.html", f"<p>links</p>{links}")
        visits, _ = browser.open_pages(image, stream.getvalue(), "static", ["/index.html"], limit=6, channel="chrome", cancelled=cancelled)
    assert trial.failed is None and "open" not in trial.text and ("tried" in trial.text) is peers
    assert not any("NOT FOR PAGES" in other.text or other.page.startswith(("file:", "http:")) for other in tried)
    assert list(visits) == ["/index.html"]
    assert reached == []


def test_pytest_runner_limits_and_local_only_command(tmp_path):
    from vassilflow.sandbox import project_runner

    args = project_runner._command("sha256:" + "0" * 64, tmp_path / "id")
    for flag in ["--network=none", "--read-only", "--user=65534:65534", "--cap-drop=ALL", "--security-opt=no-new-privileges", "--rm", "--pull=never", "--pids-limit=64", "--memory=512m"]:
        assert flag in args
    assert not any(arg.startswith(("--mount", "--volume", "--publish", "--privileged", "--env-file")) for arg in args)
    with pytest.raises(ValueError):
        project_runner._command("--privileged", tmp_path / "id")
    cancelled = threading.Event()
    cancelled.set()
    with pytest.raises(InterruptedError):
        project_runner.run_pytest("sha256:" + "0" * 64, b"", cancelled)


def test_project_snapshot_limits_and_hard_links(tmp_path, monkeypatch):
    from vassilflow.sandbox import project_tools as project

    source = tmp_path / "project"
    source.mkdir()
    target = source / "test.py"
    target.write_bytes(b"123")
    with monkeypatch.context() as patcher:
        patcher.setattr(project, "_MAX_BYTES", 2)
        with pytest.raises(OverflowError):
            project._snapshot(source, thread_data=_THREAD_DATA)
    os.link(target, tmp_path / "alias")
    with pytest.raises(PermissionError):
        project._snapshot(source, thread_data=_THREAD_DATA)


def test_project_snapshot_never_follows_links(tmp_path):
    from support.symlinks import link_directory

    from vassilflow.sandbox import project_tools as project

    source = tmp_path / "project"
    source.mkdir()
    link_directory(source / "link", tmp_path)
    with pytest.raises(PermissionError):
        project._snapshot(source, thread_data=_THREAD_DATA)


@pytest.mark.parametrize("project_id", ["p1", "other-project"])
def test_windows_project_access_follows_interactive_owner_and_image_policy(monkeypatch, project_id):
    from vassilflow.config import hitl_approval_config as policy
    from vassilflow.runtime.context_keys import PROJECT_CONTEXT_KEY
    from vassilflow.sandbox import project_tools as project

    config = SimpleNamespace(sandbox=SimpleNamespace(use="vassilflow.sandbox.local:LocalSandboxProvider"))
    ctx = {"thread_id": "t1", PROJECT_CONTEXT_KEY: {"project_id": project_id}}
    monkeypatch.setattr(policy, "os", SimpleNamespace(name="nt", environ=os.environ))
    monkeypatch.delenv("VASSILFLOW_PROJECT_TEST_RUNNERS", raising=False)
    monkeypatch.setenv("VASSILFLOW_WINDOWS_PROJECT_OWNER", "default")
    assert not project.project_tools(ctx, "default", config)
    monkeypatch.setenv("VASSILFLOW_WINDOWS_PROJECT_OWNER", "u1")
    monkeypatch.setenv("VASSILFLOW_WINDOWS_SERVICE_IMAGE", "latest")
    assert [tool.name for tool in project.project_tools(ctx, "u1", config)] == ["publish_to_desktop", "windows_project_command"]
    monkeypatch.setenv("VASSILFLOW_WINDOWS_SERVICE_IMAGE", "sha256:" + "a" * 64)
    tools = project.project_tools(ctx, "u1", config)
    assert len(tools) == 4
    for tool in tools:
        assert not {"runtime", "user_id", "image", "script", "destination", "project_id", "port"} & set(tool.tool_call_schema.model_json_schema()["properties"])
    assert not project.project_tools(ctx, "u2", config)
    assert not project.project_tools({"thread_id": "t1"}, "u1", config)
    for flag in ("non_interactive", "is_subagent", "agent_name", "channel_name", "is_bootstrap"):
        assert not project.project_tools({**ctx, flag: True}, "u1", config)


def test_windows_copy_is_exclusive_and_rejects_shortcuts(tmp_path, monkeypatch):
    from vassilflow.sandbox import project_tools, project_windows

    monkeypatch.setattr(project_windows, "_desktop", lambda: tmp_path)
    folder = tmp_path / "input"
    folder.mkdir()
    (folder / "file.txt").write_bytes(b"test")
    data, *_ = project_tools._snapshot(folder, thread_data=_THREAD_DATA)
    cancelled = threading.Event()
    project_windows._publish(data, ("export", "copy"), cancelled)
    saved = tmp_path / "export" / "copy" / "file.txt"
    assert saved.read_bytes() == b"test"
    saved.write_bytes(b"old copy")
    with pytest.raises(FileExistsError):
        project_windows._publish(data, ("export", "copy"), cancelled)
    assert saved.read_bytes() == b"old copy"
    (folder / "shortcut.LNK").write_bytes(b"test")
    data, *_ = project_tools._snapshot(folder, thread_data=_THREAD_DATA)
    with pytest.raises(PermissionError):
        project_windows._publish(data, ("export", "new"), cancelled)
    assert not (tmp_path / "export" / "new").exists()


def test_windows_service_never_exposes_docker_network_or_shell(tmp_path):
    from vassilflow.sandbox import project_service as service

    image = "sha256:" + "a" * 64
    for invalid in ("app:app --host", "--privileged", "app:app;bash", "../app:app", "a:b()"):
        with pytest.raises(ValueError):
            service.service_command(image, tmp_path / "cid", invalid)
    for entry in ("static", "app.main:app"):
        args = service.service_command(image, tmp_path / "cid", entry)
        assert {"--rm", "--network=none", "--user=65534:65534", "--pull=never", "--read-only", "--cap-drop=ALL", "--memory=512m"} <= set(args)
        assert not any(arg.startswith(("--mount", "--volume", "--publish", "--privileged", "--env-file")) for arg in args)
        assert args[-1] == entry
    with pytest.raises(PermissionError):
        service.stop_service(("other", "thread", "incarnation", "project"), "f" * 16)


@pytest.mark.parametrize("site", ["same-site", "cross-site"])
def test_windows_preview_allows_top_level_navigation_only(site):
    from vassilflow.sandbox.project_service import _allowed_request

    host = "127.0.0.1:50199"
    nav = {"Host": host, "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document", "Sec-Fetch-Site": site}
    assert _allowed_request(host, "GET", nav)
    assert not _allowed_request(host, "GET", {**nav, "Sec-Fetch-Mode": "cors"})
    assert not _allowed_request(host, "GET", {**nav, "Sec-Fetch-Dest": "iframe"})
    assert not _allowed_request(host, "GET", {**nav, "Host": "example.org"})
    assert not _allowed_request(host, "POST", nav)
    assert not _allowed_request(host, "POST", {"Host": host, "Origin": "http://127.0.0.1:2026"})
    assert _allowed_request(host, "POST", {"Host": host, "Origin": "http://" + host, "Sec-Fetch-Site": "same-origin"})


@pytest.mark.parametrize("invalid", ["bad", "[]", '{"list":"Get-Date"}', '{"x":"line1\\nline2"}', '{"cmd test":"dir"}', '{"x":42}'])
def test_windows_command_registry_is_operator_controlled(monkeypatch, invalid):
    from vassilflow.sandbox import project_windows as win

    env = "VASSILFLOW_WINDOWS_PROJECT_COMMANDS"
    monkeypatch.setenv(env, invalid)
    assert win._commands() == win._COMMANDS
    monkeypatch.setenv(env, '{"project_size":"Get-ChildItem -File -Recurse | Measure-Object Length -Sum"}')
    assert "project_size" in win.windows_tools()[1].description
    assert "Measure-Object" not in win.windows_tools()[1].description
    assert "project_size" not in win.windows_project_command.description
    with pytest.raises(PermissionError):
        win._powershell(b"", "project_size", "Get-Date", threading.Event())
    with pytest.raises(PermissionError):
        win._powershell(b"", "unknown", "Get-Date", threading.Event())
