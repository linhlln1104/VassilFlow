"""Pluggable memory manager: the factory resolves the configured backend.

Covers the drop-in contract end-to-end:
- short name -> registered backend (vassilmem / noop);
- dotted path (``module.Attr`` and ``module:Attr``) -> the same class;
- unknown value -> raise (fail-fast: a wrong store is a silent data-integrity footgun).

Also pins the noop empty-memory behaviour and the ``hasattr`` capability
probing surface (reload_memory + fact CRUD) that the gateway/client rely on.

Each test resets the singleton + backend cache and sets the config, so they
are independent of order.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from vassilflow.agents.memory import (
    MemoryManager,
    get_memory_manager,
    reset_memory_manager,
)
from vassilflow.agents.memory.backends.noop.noop_manager import NoopMemoryManager
from vassilflow.agents.memory.backends.vassilmem.vassil_mem import VassilMem
from vassilflow.config.memory_config import MemoryConfig, get_memory_config, set_memory_config


@pytest.fixture(autouse=True)
def _isolate_memory_manager():
    """Reset the singleton + restore config around every test."""
    orig = get_memory_config()
    reset_memory_manager()
    yield
    set_memory_config(orig)
    reset_memory_manager()


@pytest.mark.parametrize(
    "manager_class, expected",
    [
        ("vassilmem", VassilMem),
        ("noop", NoopMemoryManager),
        ("vassilflow.agents.memory.backends.vassilmem.vassil_mem.VassilMem", VassilMem),
        ("vassilflow.agents.memory.backends.vassilmem.vassil_mem:VassilMem", VassilMem),
        ("vassilflow.agents.memory.backends.noop.noop_manager.NoopMemoryManager", NoopMemoryManager),
        ("vassilflow.agents.memory.backends.noop.noop_manager:NoopMemoryManager", NoopMemoryManager),
    ],
)
def test_resolves_configured_backend(manager_class: str, expected: type[MemoryManager]) -> None:
    set_memory_config(MemoryConfig(manager_class=manager_class))
    manager = get_memory_manager()
    assert isinstance(manager, expected)
    # singleton: a second call returns the same instance
    assert get_memory_manager() is manager


def test_unknown_backend_raises_instead_of_falling_back() -> None:
    """An unknown manager_class is a config error: raise, don't silently fall
    back to VassilMem (memory is persistent state -- a wrong store is a silent
    data-integrity footgun)."""
    set_memory_config(MemoryConfig(manager_class="bogus-backend"))
    with pytest.raises(ValueError, match="bogus-backend"):
        get_memory_manager()


def test_noop_runs_with_empty_memory() -> None:
    set_memory_config(MemoryConfig(manager_class="noop"))
    manager = get_memory_manager()
    assert manager.get_context(user_id="u") == ""
    assert manager.search("anything") == []
    assert manager.get_memory(user_id="u") == {"facts": []}
    # writes are no-ops; memory stays empty
    manager.add("t", [], agent_name=None, user_id="u")
    manager.add_nowait("t", [], agent_name=None, user_id="u")
    assert manager.get_memory(user_id="u") == {"facts": []}


def test_tier3_hooks_have_defaults_noop_inherits() -> None:
    """warm/reload/fact CRUD are tier-3 hooks ON the ABC with defaults (no more
    ``hasattr`` probing): noop inherits ``warm``=None (nothing to warm) and
    fact-CRUD/reload raise ``NotImplementedError``. VassilMem overrides the ones
    it supports (covered elsewhere)."""
    set_memory_config(MemoryConfig(manager_class="noop"))
    noop = get_memory_manager()
    assert noop.warm() is None  # inherited default (nothing to warm)
    with pytest.raises(NotImplementedError):
        noop.reload_memory(user_id="u")
    with pytest.raises(NotImplementedError):
        noop.create_fact("x", user_id="u")
    with pytest.raises(NotImplementedError):
        noop.delete_fact("x", user_id="u")
    with pytest.raises(NotImplementedError):
        noop.update_fact("x", user_id="u")
    reset_memory_manager()


def test_vassilmem_search_works_delete_export_are_stubs() -> None:
    set_memory_config(MemoryConfig(manager_class="vassilmem"))
    vassilmem = get_memory_manager()
    # search is implemented (substring match) -- returns a list, does not raise.
    assert isinstance(vassilmem.search("q", user_id="u"), list)
    # delete_memory / export_memory remain unimplemented stubs this phase.
    with pytest.raises(NotImplementedError):
        vassilmem.delete_memory(user_id="u")
    with pytest.raises(NotImplementedError):
        vassilmem.export_memory(user_id="u")


def test_factory_raises_when_storage_path_is_existing_file(tmp_path) -> None:
    """A storage_path that resolves to an existing FILE is a config error: VassilMem
    treats storage_path as a root directory, so a file would make save's mkdir
    raise NotADirectoryError (silent write failure). Fail loud at startup (#1)."""
    file_path = tmp_path / "mem.json"
    file_path.write_text("{}", encoding="utf-8")
    set_memory_config(MemoryConfig(manager_class="vassilmem", backend_config={"storage_path": str(file_path)}))
    with pytest.raises(ValueError, match="existing file"):
        get_memory_manager()


def test_migration_drops_file_style_legacy_storage_path(caplog) -> None:
    """A legacy top-level storage_path that looks like a file (ends in .json) is
    dropped, not carried verbatim -- VassilMem now treats storage_path as a root
    directory, so carrying 'memory.json' would orphan per-user memory / hit
    NotADirectoryError. Dropping lets the factory inject runtime_home (per-user
    location unchanged). Non-file legacy fields still migrate; empty values are
    skipped silently (#1, #6)."""
    from vassilflow.config.memory_config import load_memory_config_from_dict

    with caplog.at_level("WARNING", logger="vassilflow.config.memory_config"):
        load_memory_config_from_dict({"storage_path": "memory.json", "max_facts": 50})
    cfg = get_memory_config()
    assert "storage_path" not in cfg.backend_config  # file-style dropped
    assert cfg.backend_config.get("max_facts") == 50  # non-file legacy still migrates
    assert any("looks like a file path" in r.message for r in caplog.records)


def test_empty_storage_path_factory_injects_runtime_home(tmp_path, monkeypatch) -> None:
    """Empty/absent storage_path -> factory injects runtime_home() as the root, so
    per-user memory lands at {runtime_home}/users/{uid}/memory.json (matches
    pre-abstraction per-user location). Pins the zero-config default (reviewer #1)."""
    import vassilflow.config.runtime_paths as rp

    monkeypatch.setattr(rp, "runtime_home", lambda: tmp_path)
    set_memory_config(MemoryConfig(manager_class="vassilmem"))  # no storage_path
    manager = get_memory_manager()
    assert Path(manager._config.storage_path) == tmp_path
    manager.create_fact("hello", user_id="u1", agent_name="test-agent")
    # per-user dir created under the injected runtime_home root
    user_dirs = [p.name for p in (tmp_path / "users").iterdir() if p.is_dir()]
    assert len(user_dirs) == 1


def test_shutdown_flush_has_default_and_noop_is_noop_success() -> None:
    """``shutdown_flush`` is a tier-2 method with a default (True -- backends
    without a buffer have nothing to drain), NOT abstract; noop inherits/overrides
    to True. Only ``add`` / ``get_context`` are tier-1 abstract."""
    assert "add" in MemoryManager.__abstractmethods__
    assert "get_context" in MemoryManager.__abstractmethods__
    assert "shutdown_flush" not in MemoryManager.__abstractmethods__
    reset_memory_manager()
    set_memory_config(MemoryConfig(manager_class="noop"))
    noop = get_memory_manager()
    assert noop.shutdown_flush(1.0) is True
    reset_memory_manager()


def test_vassilmem_shutdown_flush_delegates_to_queue_flush_sync() -> None:
    """VassilMem.shutdown_flush delegates to its queue's bounded flush_sync,
    forwarding the host-owned timeout budget unchanged."""
    reset_memory_manager()
    set_memory_config(MemoryConfig(manager_class="vassilmem"))
    vassilmem = get_memory_manager()
    with patch.object(vassilmem._queue, "flush_sync", return_value=True) as spy:
        assert vassilmem.shutdown_flush(7.0) is True
        spy.assert_called_once_with(7.0)
    reset_memory_manager()


def test_vassilmem_shutdown_flush_drains_a_pending_update() -> None:
    """End-to-end: a pending update sitting in VassilMem's queue is drained
    within the timeout on shutdown_flush (the loss-on-exit bug the ABC method
    fixes). The drain skips inter-item sleep so the budget goes to LLM calls."""
    from vassilflow.agents.memory.backends.vassilmem.vassilmem.core.queue import ConversationContext

    reset_memory_manager()
    set_memory_config(MemoryConfig(manager_class="vassilmem"))
    vassilmem = get_memory_manager()
    # Inject a mock updater so no real LLM call is made; both items "succeed".
    mock_updater = MagicMock()
    mock_updater.update_memory.return_value = True
    vassilmem._queue._updater = mock_updater
    vassilmem._queue._items = [ConversationContext(thread_id=f"t{i}", messages=["m"], agent_name="lead_agent") for i in range(3)]
    assert vassilmem.shutdown_flush(5.0) is True
    assert vassilmem._queue.pending_count == 0
    assert mock_updater.update_memory.call_count == 3
    reset_memory_manager()


@pytest.mark.parametrize(
    ("data_policy", "locality", "builds_own_model"),
    [("any", None, True), ("local_only", None, False), ("local_only", "remote", False), ("local_only", "local", True)],
)
def test_local_only_policy_governs_the_backends_own_model(tmp_path, monkeypatch, data_policy, locality, builds_own_model) -> None:
    """VassilMem builds its own model outside create_chat_model, so the host applies
    model_policy.data_policy to that block. An undeclared or remote model under
    local_only leaves the backend with no model (extraction stops) rather than
    sending conversation text there or switching to another model."""
    from types import SimpleNamespace

    from vassilflow.config.model_policy_config import ModelPolicyConfig

    monkeypatch.setattr("vassilflow.config.app_config.get_app_config", lambda: SimpleNamespace(model_policy=ModelPolicyConfig(data_policy=data_policy)))
    host_default = MagicMock(side_effect=AssertionError("the host default must not replace a configured memory model"))
    monkeypatch.setattr("vassilflow.agents.memory.manager._host_default_llm", host_default)
    model = {"provider": "openai", "model": "memory-model", "base_url": "https://api.remote.example.test/v1", "api_key": "synthetic-test-key"}
    if locality is not None:
        model["locality"] = locality
    set_memory_config(MemoryConfig(manager_class="vassilmem", backend_config={"storage_path": str(tmp_path), "model": model}))

    manager = get_memory_manager()

    assert (manager._llm is not None) is builds_own_model
    # The declaration is host metadata; the backend's model block never carries it.
    assert "locality" not in (manager._config.model.model_dump() if manager._config.model else {})
    host_default.assert_not_called()


@pytest.mark.parametrize("locality,backend_model,local", [("local", {}, True), ("remote", {}, False), ("remote", {"model": "m", "locality": "local"}, True), ("local", {"model": "m"}, False)])
def test_the_shared_manager_ignores_the_project_of_the_chat_that_builds_it(tmp_path, monkeypatch, locality, backend_model, local) -> None:
    from types import SimpleNamespace

    import vassilflow.agents.memory.manager as manager_module
    from vassilflow.config.model_policy_config import ModelPolicyConfig
    from vassilflow.models.data_policy import local_only_project, project_model_policy

    config = SimpleNamespace(model_policy=ModelPolicyConfig(), models=[SimpleNamespace(name="default", locality=locality)])
    monkeypatch.setattr("vassilflow.config.app_config.get_app_config", lambda: config)
    seen = []
    monkeypatch.setattr(manager_module, "_host_default_llm", lambda: seen.append(local_only_project()) or object())
    model = {**backend_model, "provider": "openai", "base_url": "http://127.0.0.1:1/v1", "api_key": "synthetic-test-key"} if backend_model else {}
    set_memory_config(MemoryConfig(manager_class="vassilmem", backend_config={"storage_path": str(tmp_path), **({"model": model} if model else {})}))
    with project_model_policy("p1"):
        manager = get_memory_manager()
        assert local_only_project() == "p1"
    assert manager._llm is not None and seen == ([] if backend_model else [None])
    assert manager_module._memory_model_local is local


def test_former_backend_name_selects_the_renamed_backend():
    from vassilflow.config.memory_config import MemoryConfig

    assert MemoryConfig(manager_class="deermem").manager_class == MemoryConfig().manager_class == "vassilmem"
    assert MemoryConfig(manager_class="mem0").manager_class == "mem0"
