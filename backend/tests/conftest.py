"""Test configuration for the backend test suite.

Sets up sys.path and pre-mocks modules that would cause circular import
issues when unit-testing lightweight config/registry code in isolation.
"""

from __future__ import annotations

import errno
import importlib.util
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

# Make 'app' and 'vassilflow' importable from any working directory
sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

# Break the circular import chain that exists in production code:
#   vassilflow.subagents.__init__
#     -> .executor (SubagentExecutor, SubagentResult)
#       -> vassilflow.agents.thread_state
#         -> vassilflow.agents.__init__
#           -> lead_agent.agent
#             -> subagent_limit_middleware
#               -> vassilflow.subagents.executor  <-- circular!
#
# By injecting a mock for vassilflow.subagents.executor *before* any test module
# triggers the import, __init__.py's "from .executor import ..." succeeds
# immediately without running the real executor module.
_executor_mock = MagicMock()
_executor_mock.SubagentExecutor = MagicMock
_executor_mock.SubagentResult = MagicMock
_executor_mock.SubagentStatus = MagicMock
_executor_mock.MAX_CONCURRENT_SUBAGENTS = 3
_executor_mock.get_background_task_result = MagicMock()

sys.modules["vassilflow.subagents.executor"] = _executor_mock


@pytest.fixture(scope="session", autouse=True)
def _isolate_developer_checkout(tmp_path_factory):
    """Run the suite as on a clean checkout, away from the developer's own files.

    Without this, ``get_app_config()`` falls back to the repository's real
    ``config.yaml`` and the state directory is the real ``backend/.vassilflow``:
    results then depend on local settings and on what earlier runs left behind,
    and tests write into the developer's data. Live tests need both, so they
    keep them.
    """
    if os.getenv("VASSILFLOW_RUN_LIVE_TESTS") == "1":
        yield
        return
    with pytest.MonkeyPatch.context() as patcher:
        patcher.setenv("VASSILFLOW_HOME", str(tmp_path_factory.mktemp("vassilflow-home")))
        patcher.setattr("vassilflow.config.app_config._legacy_config_candidates", lambda: ())
        yield


@pytest.fixture
def run_lease_clock(monkeypatch):
    """Control run and lease timestamps without changing SQLite or PostgreSQL server time."""
    import asyncio
    from datetime import UTC, datetime, timedelta

    from vassilflow.persistence.run import model as run_model
    from vassilflow.persistence.run import sql as run_sql
    from vassilflow.runtime.runs import manager as run_manager
    from vassilflow.runtime.runs.store import memory
    from vassilflow.utils import time as runtime_time

    class ClockType(type):
        def __instancecheck__(cls, instance):
            return isinstance(instance, datetime)

    # Preserve ordinary datetimes when serializing rows and binding SQL values.
    class Clock(datetime, metaclass=ClockType):
        current = datetime.now(UTC)
        fromisoformat = staticmethod(datetime.fromisoformat)

        @classmethod
        def now(cls, tz=None):
            return cls.current.replace(tzinfo=None) if tz is None else cls.current.astimezone(tz)

        @classmethod
        def track_loop(cls):
            # Opt in only for deadline tests. Real time keeps ticking so a stalled
            # worker still times out, even when the test stops advancing the clock.
            loop = asyncio.get_running_loop()
            real_time = loop.time
            start = cls.current
            monkeypatch.setattr(loop, "time", lambda: real_time() + (cls.current - start).total_seconds())

        @classmethod
        async def advance_past(cls, deadline):
            cls.current = deadline + timedelta(milliseconds=50)
            # Queue behind all timers due at the original deadline.
            elapsed = asyncio.Event()
            asyncio.get_running_loop().call_later(0, elapsed.set)
            await elapsed.wait()

    for module in (run_manager, memory, run_model, run_sql, runtime_time):
        monkeypatch.setattr(module, "datetime", Clock)
    return Clock


@pytest.fixture
def set_launch_db_time(monkeypatch):
    """Advance the database clock for launch leases independently of the poll timestamp."""
    from datetime import timedelta

    from sqlalchemy import literal

    from vassilflow.persistence.scheduled_task_runs import sql

    def set_time(now):
        monkeypatch.setattr(sql, "_launch_lease_time", lambda session, *, seconds_from_now=0: literal(now + timedelta(seconds=seconds_from_now)))

    return set_time


@pytest.fixture()
def provisioner_module():
    """Load docker/provisioner/app.py as an importable test module.

    Shared by test_provisioner_kubeconfig and test_provisioner_pvc_volumes so
    that any change to the provisioner entry-point path or module name only
    needs to be updated in one place.
    """
    repo_root = Path(__file__).resolve().parents[2]
    module_path = repo_root / "docker" / "provisioner" / "app.py"
    spec = importlib.util.spec_from_file_location("provisioner_app_test", module_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    previous_module = sys.modules.get(spec.name)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
        yield module
    finally:
        if previous_module is None:
            sys.modules.pop(spec.name, None)
        else:
            sys.modules[spec.name] = previous_module


@pytest.fixture
def isolated_extensions_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Keep each test's extensions file and last-known-good cache together."""
    from vassilflow.config.extensions_config import reset_extensions_config

    path = tmp_path / "extensions_config.json"
    path.write_text("{}", encoding="utf-8", newline="\n")
    monkeypatch.setenv("VASSILFLOW_EXTENSIONS_CONFIG_PATH", str(path))
    # Restoring the environment alone leaves the last loaded middleware cached.
    reset_extensions_config()
    try:
        yield path
    finally:
        reset_extensions_config()


# ---------------------------------------------------------------------------
# Auto-set user context for every test unless marked no_auto_user
# ---------------------------------------------------------------------------
#
# Repository methods read ``user_id`` from a contextvar by default
# (see ``vassilflow.runtime.user_context``). Without this fixture, every
# pre-existing persistence test would raise RuntimeError because the
# contextvar is unset. The fixture sets a default test user on every
# test; tests that explicitly want to verify behaviour *without* a user
# context should mark themselves ``@pytest.mark.no_auto_user``.


@pytest.fixture(autouse=True)
def _reset_sandbox_authz_config_state():
    """Reset the process-global authorization-config flag between tests.

    Several suites exercise the real ``safe_app_config()`` with an
    authorization-enabled config, while config-less suites rely on its no-op
    branch. Reset the flag for every test so collection order and pytest shard
    ordering cannot leak authorization state across modules.
    """
    from vassilflow.authz import sandbox_authz

    sandbox_authz._authorization_config_loaded = False
    yield
    sandbox_authz._authorization_config_loaded = False


@pytest.fixture(autouse=True)
def _reset_skill_storage_singleton():
    """Reset the SkillStorage singleton between tests to prevent cross-test contamination."""
    try:
        from vassilflow.skills.storage import reset_skill_storage
    except ImportError:
        yield
        return
    reset_skill_storage()
    try:
        yield
    finally:
        reset_skill_storage()


@pytest.fixture(autouse=True)
def _reset_frozen_checkpoint_channel_mode(monkeypatch):
    """Reset the process-global frozen checkpoint channel mode between tests.

    Production treats ``checkpoint_channel_mode`` (and the delta
    ``snapshot_frequency`` frozen alongside it) as restart-required: the
    first client/app freezes it for the process. The test suite builds many
    clients and apps with different modes in one process, so the freeze must
    not leak across tests. Mirrors the per-test ``monkeypatch.setattr``
    resets already used in test_client.py / test_lead_agent_model_resolution.py.
    """
    from vassilflow.runtime import checkpoint_mode

    monkeypatch.setattr(checkpoint_mode, "_frozen_checkpoint_channel_mode", None)
    monkeypatch.setattr(checkpoint_mode, "_frozen_checkpoint_snapshot_frequency", None)
    yield


@pytest.fixture(autouse=True)
def _restore_title_config_singleton():
    """Reset ``_title_config`` to its pristine default after every test.

    ``AppConfig.from_file()`` writes the on-disk ``title`` block into the
    module-level singleton (``config/app_config.py`` calls
    ``load_title_config_from_dict``). Any test that loads the real
    ``config.yaml`` therefore leaves the singleton in a state that
    ``test_title_middleware_core_logic.py`` does not expect; that suite
    relies on the pristine ``TitleConfig()`` default (``enabled=True``).
    We restore the default after every test so test files stay
    independent regardless of order.
    """
    try:
        from vassilflow.config.title_config import reset_title_config
    except ImportError:
        yield
        return

    try:
        yield
    finally:
        reset_title_config()


@pytest.fixture(autouse=True)
def _isolate_trace_context():
    """Give every test an unbound request trace context.

    Entry points bind a trace id unconditionally, and ``ensure_trace_id()``
    binds one for the remainder of whatever context it is called in. pytest
    runs the whole session in a single context, so without this reset one
    test's trace would leak into the next and quietly satisfy assertions
    about ids the test under exercise never bound.
    """
    from vassilflow.trace_context import bind_trace_id, reset_trace_id

    token = bind_trace_id(None)
    try:
        yield
    finally:
        reset_trace_id(token)


@pytest.fixture(autouse=True)
def _auto_user_context(request):
    """Inject a default ``test-user-autouse`` into the contextvar.

    Opt-out via ``@pytest.mark.no_auto_user``. Uses lazy import so that
    tests which don't touch the persistence layer never pay the cost
    of importing runtime.user_context.
    """
    if request.node.get_closest_marker("no_auto_user"):
        yield
        return

    try:
        from vassilflow.runtime.user_context import (
            reset_current_user,
            set_current_user,
        )
    except ImportError:
        yield
        return

    user = SimpleNamespace(id="test-user-autouse", email="test@local")
    token = set_current_user(user)
    try:
        yield
    finally:
        reset_current_user(token)


@pytest.fixture
def load_document_converter():
    """Install one extension document converter as the process's loaded extensions."""
    from vassilflow_extension_api import DocumentConverterRegistry, require_capability

    from vassilflow.extensions import ExtensionRegistry, reset_loaded_extensions, set_loaded_extensions

    def load(convert, suffixes=(".hwp",), name="demo") -> None:
        registry = ExtensionRegistry()
        with registry.attributed_to("ext-a"):
            require_capability(registry, DocumentConverterRegistry).document_converter(name, suffixes, convert)
        set_loaded_extensions(registry.build())

    yield load
    reset_loaded_extensions()


@pytest.fixture(scope="session")
def ci_pytest_markers() -> dict[str, str]:
    """Check the expanded selectors, including targets that share Make variables."""
    import shlex
    import shutil
    import subprocess

    if not shutil.which("make"):
        pytest.skip("checking expanded test targets requires make")
    backend = Path(__file__).resolve().parents[1]
    markers = {}
    for target in ("test-shard", "test-shard-durations", "test-shard-manifest", "test-shard-sample", "test-benchmark", "test-bundled-extensions"):
        output = subprocess.check_output(["make", "-n", target], cwd=backend, text=True)
        (command,) = [line for line in output.splitlines() if "uv run pytest" in line]
        args = shlex.split(command)
        assert args.count("-m") == 1, target
        markers[target] = args[args.index("-m") + 1]
        if target.startswith("test-shard"):
            assert markers[target] == markers["test-shard"], target
    return markers


@pytest.fixture(scope="session")
def ci_marked_modules() -> dict[str, set[str]]:
    """Discover both CI selections in one pass per pytest session."""
    import ast
    import unicodedata

    tests_dir = Path(__file__).resolve().parent
    marked = {"benchmark": set(), "bundled_extension": set()}
    for path in tests_dir.rglob("test_*.py"):
        source = path.read_text(encoding="utf-8")
        # CI can run the checks in separate processes. Skip parsing non-candidates
        # in each one, accounting for Python's NFKC normalization of identifiers.
        if "pytestmark" not in unicodedata.normalize("NFKC", source):
            continue
        for node in ast.parse(source, filename=str(path)).body:
            if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "pytestmark" for target in node.targets):
                # Check only the pytestmark value so marker names in unrelated strings don't count.
                value = ast.dump(node.value)
                for marker, modules in marked.items():
                    if marker in value:
                        modules.add(path.relative_to(tests_dir).as_posix())
    return marked


@pytest.fixture()
def symlink_or_skip():
    """Create a symlink or skip when the host does not grant that capability."""

    def create(
        link: Path,
        target: Path,
        *,
        target_is_directory: bool = False,
    ) -> None:
        try:
            link.symlink_to(target, target_is_directory=target_is_directory)
        except NotImplementedError as exc:
            pytest.skip(f"symlinks are not available on this platform: {exc}")
        except OSError as exc:
            unavailable = (
                exc.errno
                in {
                    errno.EACCES,
                    errno.EPERM,
                    errno.ENOTSUP,
                }
                or getattr(exc, "winerror", None) == 1314
            )
            if unavailable:
                pytest.skip(f"symlink creation requires host support or elevated privileges: {exc}")
            raise

    return create


@pytest.fixture
def sample_builtin_registry(monkeypatch):
    """Install a sample domain only in tests exercising curated Agent contracts."""
    from sample_agent_fixture import SAMPLE_AGENT

    from vassilflow.config import builtin_agents

    monkeypatch.setattr(builtin_agents, "_BUILTIN_AGENTS", (SAMPLE_AGENT,))
    monkeypatch.setattr(builtin_agents, "_BUILTIN_AGENTS_BY_NAME", {SAMPLE_AGENT.name: SAMPLE_AGENT})
