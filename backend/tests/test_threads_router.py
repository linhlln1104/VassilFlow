import asyncio
import re
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from _router_auth_helpers import make_authed_test_app
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore

from app.gateway.routers import threads
from vassilflow.config.paths import Paths
from vassilflow.persistence.thread_meta import THREAD_PINNED_METADATA_KEY, InvalidMetadataFilterError
from vassilflow.persistence.thread_meta.memory import THREADS_NS, MemoryThreadMetaStore
from vassilflow.runtime import RunManager
from vassilflow.runtime.context_compaction import ThreadCompactionResult

_ISO_TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")


class _PermissiveThreadMetaStore(MemoryThreadMetaStore):
    """Memory store that skips user-id filtering for router tests.

    Owner isolation is exercised separately in
    ``test_memory_thread_meta_isolation.py``. Router tests need to drive
    the FastAPI surface end-to-end with a single fixed app user, but the
    stub auth middleware in ``_router_auth_helpers`` stamps a fresh UUID
    on every request, so the production filtering would reject every
    pre-seeded record. Bypass that filter so the test can focus on the
    timestamp wire format.
    """

    async def _get_owned_record(self, thread_id, user_id, method_name):  # type: ignore[override]
        item = await self._store.aget(THREADS_NS, thread_id)
        return dict(item.value) if item is not None else None

    async def check_access(self, thread_id, user_id, *, require_existing=False):  # type: ignore[override]
        item = await self._store.aget(THREADS_NS, thread_id)
        if item is None:
            return not require_existing
        return True

    async def create(self, thread_id, *, assistant_id=None, user_id=None, display_name=None, metadata=None):  # type: ignore[override]
        return await super().create(thread_id, assistant_id=assistant_id, user_id=None, display_name=display_name, metadata=metadata)

    async def search(self, *, metadata=None, status=None, limit=100, offset=0, user_id=None, archived=None):  # type: ignore[override]
        return await super().search(metadata=metadata, status=status, limit=limit, offset=offset, user_id=None, archived=archived)


def _build_thread_app() -> tuple[FastAPI, InMemoryStore, InMemorySaver]:
    """Build a stub-authed FastAPI app wired with an in-memory ThreadMetaStore.

    The thread_store on ``app.state`` is a permissive subclass of
    ``MemoryThreadMetaStore`` so tests can drive ``/api/threads``
    end-to-end and pre-seed legacy records via the underlying BaseStore.

    Returns ``(app, store, checkpointer)`` for direct seeding/inspection.
    """
    app = make_authed_test_app()
    store = InMemoryStore()
    checkpointer = InMemorySaver()
    app.state.store = store
    app.state.checkpointer = checkpointer
    app.state.run_manager = RunManager()
    app.state.thread_store = _PermissiveThreadMetaStore(store)
    app.include_router(threads.router)
    return app, store, checkpointer


def test_thread_responses_expose_canonical_assistant_id() -> None:
    app, _store, _checkpointer = _build_thread_app()

    with TestClient(app) as client:
        created = client.post(
            "/api/threads",
            json={
                "thread_id": "agent-thread",
                "assistant_id": "Report_AGENT",
                "metadata": {"agent_name": "forged", "label": "kept"},
            },
        )
        fetched = client.get("/api/threads/agent-thread")
        searched = client.post("/api/threads/search", json={})

    assert created.status_code == 200
    assert created.json()["assistant_id"] == "report-agent"
    assert created.json()["metadata"] == {"label": "kept"}
    assert fetched.json()["assistant_id"] == "report-agent"
    row = next(item for item in searched.json() if item["thread_id"] == "agent-thread")
    assert row["assistant_id"] == "report-agent"


def test_default_thread_persists_canonical_assistant_id() -> None:
    import asyncio

    app, store, _checkpointer = _build_thread_app()

    with TestClient(app) as client:
        created = client.post(
            "/api/threads",
            json={"thread_id": "default-thread"},
        )

    assert created.status_code == 200
    assert created.json()["assistant_id"] == "lead_agent"
    stored = asyncio.run(store.aget(THREADS_NS, "default-thread"))
    assert stored is not None
    assert stored.value["assistant_id"] == "lead_agent"


def test_idempotent_thread_create_rejects_different_agent() -> None:
    app, _store, _checkpointer = _build_thread_app()

    with TestClient(app) as client:
        first = client.post(
            "/api/threads",
            json={"thread_id": "bound-thread", "assistant_id": "writer"},
        )
        second = client.post(
            "/api/threads",
            json={"thread_id": "bound-thread", "assistant_id": "researcher"},
        )

    assert first.status_code == 200
    assert second.status_code == 409


def test_delete_thread_data_removes_thread_directory(tmp_path):
    paths = Paths(tmp_path)
    thread_dir = paths.thread_dir("thread-cleanup")
    workspace = paths.sandbox_work_dir("thread-cleanup")
    uploads = paths.sandbox_uploads_dir("thread-cleanup")
    outputs = paths.sandbox_outputs_dir("thread-cleanup")

    for directory in [workspace, uploads, outputs]:
        directory.mkdir(parents=True, exist_ok=True)
    (workspace / "notes.txt").write_text("hello", encoding="utf-8")
    (uploads / "report.pdf").write_bytes(b"pdf")
    (outputs / "result.json").write_text("{}", encoding="utf-8")

    assert thread_dir.exists()

    response = threads._delete_thread_data("thread-cleanup", paths=paths)

    assert response.success is True
    assert not thread_dir.exists()


def test_delete_thread_data_is_idempotent_for_missing_directory(tmp_path):
    paths = Paths(tmp_path)

    response = threads._delete_thread_data("missing-thread", paths=paths)

    assert response.success is True
    assert not paths.thread_dir("missing-thread").exists()


def test_delete_thread_data_rejects_invalid_thread_id(tmp_path):
    paths = Paths(tmp_path)

    with pytest.raises(HTTPException) as exc_info:
        threads._delete_thread_data("../escape", paths=paths)

    assert exc_info.value.status_code == 422
    assert "Invalid thread_id" in exc_info.value.detail


def test_delete_thread_route_cleans_thread_directory(tmp_path):
    from vassilflow.runtime.user_context import get_effective_user_id

    paths = Paths(tmp_path)
    user_id = get_effective_user_id()
    thread_dir = paths.thread_dir("thread-route", user_id=user_id)
    paths.sandbox_work_dir("thread-route", user_id=user_id).mkdir(parents=True, exist_ok=True)
    (paths.sandbox_work_dir("thread-route", user_id=user_id) / "notes.txt").write_text("hello", encoding="utf-8")

    app = make_authed_test_app()
    app.include_router(threads.router)

    with patch("app.gateway.routers.threads.get_paths", return_value=paths):
        with TestClient(app) as client:
            response = client.delete("/api/threads/thread-route")

    assert response.status_code == 200
    assert response.json() == {"success": True, "message": "Deleted local thread data for thread-route"}
    assert not thread_dir.exists()


def test_delete_thread_route_cancels_memory_updates(tmp_path):
    paths = Paths(tmp_path)
    memory_queue = MagicMock()
    app = make_authed_test_app()
    app.include_router(threads.router)

    with (
        patch("app.gateway.routers.threads.get_paths", return_value=paths),
        patch("app.gateway.routers.threads.get_effective_user_id", return_value="user-42"),
        patch("app.gateway.routers.threads.get_memory_queue", return_value=memory_queue),
        TestClient(app) as client,
    ):
        response = client.delete("/api/threads/thread-memory-cleanup")

    assert response.status_code == 200
    memory_queue.discard_thread.assert_called_once_with("thread-memory-cleanup", user_id="user-42")


def test_delete_thread_route_rejects_invalid_thread_id(tmp_path):
    paths = Paths(tmp_path)

    app = make_authed_test_app()
    app.include_router(threads.router)

    with patch("app.gateway.routers.threads.get_paths", return_value=paths):
        with TestClient(app) as client:
            response = client.delete("/api/threads/../escape")

    assert response.status_code == 404


def test_delete_thread_route_returns_422_for_route_safe_invalid_id(tmp_path):
    paths = Paths(tmp_path)

    app = make_authed_test_app()
    app.include_router(threads.router)

    with patch("app.gateway.routers.threads.get_paths", return_value=paths):
        with TestClient(app) as client:
            response = client.delete("/api/threads/thread.with.dot")

    assert response.status_code == 422
    assert "Invalid thread_id" in response.json()["detail"]


def test_delete_thread_data_returns_generic_500_error(tmp_path):
    paths = Paths(tmp_path)

    with (
        patch.object(paths, "delete_thread_dir", side_effect=OSError("/secret/path")),
        patch.object(threads.logger, "exception") as log_exception,
    ):
        with pytest.raises(HTTPException) as exc_info:
            threads._delete_thread_data("thread-cleanup", paths=paths)

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to delete local thread data."
    assert "/secret/path" not in exc_info.value.detail
    log_exception.assert_called_once_with("Failed to delete thread data for %s", "thread-cleanup")


# ── Server-reserved metadata key stripping ──────────────────────────────────


def test_strip_reserved_metadata_removes_user_id():
    """Client-supplied user_id is dropped to prevent reflection attacks."""
    out = threads._strip_reserved_metadata({"user_id": "victim-id", "title": "ok"})
    assert out == {"title": "ok"}


def test_strip_reserved_metadata_passes_through_safe_keys():
    """Non-reserved keys are preserved verbatim."""
    md = {"title": "ok", "tags": ["a", "b"], "custom": {"x": 1}}
    assert threads._strip_reserved_metadata(md) == md


def test_strip_reserved_metadata_empty_input():
    """Empty / None metadata returns same object — no crash."""
    assert threads._strip_reserved_metadata({}) == {}


def test_strip_reserved_metadata_strips_all_reserved_keys():
    out = threads._strip_reserved_metadata({"user_id": "x", "keep": "me"})
    assert out == {"keep": "me"}


# ---------------------------------------------------------------------------
# ISO 8601 timestamp contract (issue #2594)
# ---------------------------------------------------------------------------
#
# Threads endpoints document ``created_at`` / ``updated_at`` as ISO
# timestamps and that is the format LangGraph Platform uses
# (``langgraph_sdk.schema.Thread.created_at: datetime`` JSON-encodes to
# ISO 8601). The tests below pin that contract end-to-end and also
# exercise the ``coerce_iso`` healing path for legacy unix-timestamp
# records written by older Gateway versions.


def test_create_thread_returns_iso_timestamps() -> None:
    app, _store, _checkpointer = _build_thread_app()

    with TestClient(app) as client:
        response = client.post("/api/threads", json={"metadata": {}})

    assert response.status_code == 200, response.text
    body = response.json()
    assert _ISO_TIMESTAMP_RE.match(body["created_at"]), body["created_at"]
    assert _ISO_TIMESTAMP_RE.match(body["updated_at"]), body["updated_at"]
    assert body["created_at"] == body["updated_at"]


def test_compact_thread_route_returns_compaction_result(monkeypatch) -> None:
    app, _store, _checkpointer = _build_thread_app()
    captured: dict[str, object] = {}

    async def _fake_compact_thread_context(checkpointer, thread_id, *, keep=None, force=True, user_id=None, agent_name=None):
        captured.update(
            {
                "checkpointer": checkpointer,
                "thread_id": thread_id,
                "keep": keep,
                "force": force,
                "user_id": user_id,
                "agent_name": agent_name,
            }
        )
        return ThreadCompactionResult(
            thread_id=thread_id,
            compacted=True,
            removed_message_count=4,
            preserved_message_count=2,
            summary_updated=True,
            checkpoint_id="ckpt-new",
            total_tokens=123,
        )

    monkeypatch.setattr(threads, "compact_thread_context", _fake_compact_thread_context)

    with TestClient(app) as client:
        create_response = client.post(
            "/api/threads",
            json={
                "thread_id": "thread-compact",
                "assistant_id": "research-agent",
                "metadata": {},
            },
        )
        assert create_response.status_code == 200, create_response.text
        response = client.post(
            "/api/threads/thread-compact/compact",
            json={
                "force": False,
                "keep": {"type": "messages", "value": 3},
            },
        )

    assert response.status_code == 200, response.text
    assert response.json() == {
        "thread_id": "thread-compact",
        "compacted": True,
        "reason": None,
        "removed_message_count": 4,
        "preserved_message_count": 2,
        "summary_updated": True,
        "checkpoint_id": "ckpt-new",
        "total_tokens": 123,
    }
    assert captured["checkpointer"] is _checkpointer
    assert captured["thread_id"] == "thread-compact"
    assert captured["keep"] == ("messages", 3)
    assert captured["force"] is False
    assert captured["agent_name"] == "research-agent"
    assert isinstance(captured["user_id"], str)


def test_compact_thread_route_rejects_conflicting_agent_claim(monkeypatch) -> None:
    app, _store, _checkpointer = _build_thread_app()
    called = False

    async def _fake_compact_thread_context(*args, **kwargs):
        nonlocal called
        called = True
        return ThreadCompactionResult(thread_id="thread-compact", compacted=True)

    monkeypatch.setattr(threads, "compact_thread_context", _fake_compact_thread_context)

    with TestClient(app) as client:
        create_response = client.post(
            "/api/threads",
            json={
                "thread_id": "thread-compact",
                "assistant_id": "research-agent",
            },
        )
        assert create_response.status_code == 200, create_response.text
        response = client.post(
            "/api/threads/thread-compact/compact",
            json={"agent_name": "other-agent"},
        )

    assert response.status_code == 400
    assert "conflicts with assistant_id" in response.json()["detail"]
    assert called is False


def test_compact_thread_route_rejects_inflight_run(monkeypatch) -> None:
    import asyncio

    app, _store, _checkpointer = _build_thread_app()
    called = False

    async def _fake_compact_thread_context(*args, **kwargs):
        nonlocal called
        called = True
        return ThreadCompactionResult(thread_id="thread-compact", compacted=True)

    monkeypatch.setattr(threads, "compact_thread_context", _fake_compact_thread_context)
    asyncio.run(app.state.run_manager.create_or_reject("thread-compact"))

    with TestClient(app) as client:
        create_response = client.post("/api/threads", json={"thread_id": "thread-compact", "metadata": {}})
        assert create_response.status_code == 200, create_response.text
        response = client.post("/api/threads/thread-compact/compact", json={})

    assert response.status_code == 409
    assert "run in flight" in response.json()["detail"]
    assert called is False


def test_internal_owner_header_assigns_thread_to_owner() -> None:
    import asyncio

    from app.gateway.internal_auth import INTERNAL_OWNER_USER_ID_HEADER_NAME, INTERNAL_SYSTEM_ROLE

    store = InMemoryStore()
    checkpointer = InMemorySaver()
    thread_store = MemoryThreadMetaStore(store)
    request = SimpleNamespace(
        headers={INTERNAL_OWNER_USER_ID_HEADER_NAME: "owner-1"},
        state=SimpleNamespace(user=SimpleNamespace(id="default", system_role=INTERNAL_SYSTEM_ROLE)),
        app=SimpleNamespace(state=SimpleNamespace(checkpointer=checkpointer, thread_store=thread_store)),
    )

    async def _scenario():
        response = await threads.create_thread(
            threads.ThreadCreateRequest(thread_id="channel-thread", metadata={}),
            request,
        )
        owner_row = await thread_store.get("channel-thread", user_id="owner-1")
        internal_row = await thread_store.get("channel-thread", user_id="default")
        return response, owner_row, internal_row

    response, owner_row, internal_row = asyncio.run(_scenario())

    assert response.thread_id == "channel-thread"
    assert owner_row is not None
    assert owner_row["user_id"] == "owner-1"
    assert internal_row is None


def test_get_thread_returns_iso_for_legacy_unix_record() -> None:
    """A thread record written by older versions stores ``time.time()``
    floats. ``get_thread`` must transparently surface them as ISO so the
    frontend's ``new Date(...)`` parser does not break.
    """
    app, store, checkpointer = _build_thread_app()

    legacy_thread_id = "legacy-thread"
    legacy_ts = "1777252410.411327"

    async def _seed() -> None:
        await store.aput(
            THREADS_NS,
            legacy_thread_id,
            {
                "thread_id": legacy_thread_id,
                "status": "idle",
                "created_at": legacy_ts,
                "updated_at": legacy_ts,
                "metadata": {},
            },
        )
        from langgraph.checkpoint.base import empty_checkpoint

        await checkpointer.aput(
            {"configurable": {"thread_id": legacy_thread_id, "checkpoint_ns": ""}},
            empty_checkpoint(),
            {"step": -1, "source": "input", "writes": None, "parents": {}},
            {},
        )

    import asyncio

    asyncio.run(_seed())

    with TestClient(app) as client:
        response = client.get(f"/api/threads/{legacy_thread_id}")

    assert response.status_code == 200, response.text
    body = response.json()
    assert _ISO_TIMESTAMP_RE.match(body["created_at"]), body["created_at"]
    assert _ISO_TIMESTAMP_RE.match(body["updated_at"]), body["updated_at"]


@pytest.mark.parametrize("key", [THREAD_PINNED_METADATA_KEY, "vassilflow_archived"])
def test_patch_thread_pin_returns_iso_and_preserves_updated_at(key) -> None:
    """A pin/unpin PATCH must not bump ``updated_at``.

    Pinning or unpinning a chat does not represent conversation activity.
    Timestamps are still surfaced as ISO via ``coerce_iso``.
    """
    app, store, _checkpointer = _build_thread_app()
    thread_id = "patch-target"

    legacy_created = "1777000000.000000"
    legacy_updated = "1777000000.000000"

    async def _seed() -> None:
        await store.aput(
            THREADS_NS,
            thread_id,
            {
                "thread_id": thread_id,
                "status": "idle",
                "created_at": legacy_created,
                "updated_at": legacy_updated,
                "metadata": {"k": "v0"},
            },
        )

    import asyncio

    asyncio.run(_seed())

    with TestClient(app) as client:
        response = client.patch(
            f"/api/threads/{thread_id}",
            json={"metadata": {key: True}},
        )

    assert response.status_code == 200, response.text
    body = response.json()
    assert _ISO_TIMESTAMP_RE.match(body["created_at"]), body["created_at"]
    assert _ISO_TIMESTAMP_RE.match(body["updated_at"]), body["updated_at"]
    # ``touch=False`` preserves the original ``updated_at``; both timestamps
    # derive from the same legacy value, so they coerce to the same ISO string.
    assert body["updated_at"] == body["created_at"]
    assert body["metadata"] == {"k": "v0", key: True}


def test_patch_thread_non_pin_metadata_bumps_updated_at() -> None:
    """The public metadata PATCH endpoint still bumps recency by default."""
    app, store, _checkpointer = _build_thread_app()
    thread_id = "patch-target"

    legacy_created = "946684800.000000"
    legacy_updated = "946684800.000000"

    async def _seed() -> None:
        await store.aput(
            THREADS_NS,
            thread_id,
            {
                "thread_id": thread_id,
                "status": "idle",
                "created_at": legacy_created,
                "updated_at": legacy_updated,
                "metadata": {"k": "v0"},
            },
        )

    import asyncio

    asyncio.run(_seed())

    with TestClient(app) as client:
        response = client.patch(f"/api/threads/{thread_id}", json={"metadata": {"k": "v1"}})

    assert response.status_code == 200, response.text
    body = response.json()
    assert _ISO_TIMESTAMP_RE.match(body["updated_at"]), body["updated_at"]
    assert body["updated_at"] != body["created_at"]
    assert body["metadata"] == {"k": "v1"}


def test_search_threads_normalizes_legacy_unix_seconds_to_iso() -> None:
    """``MemoryThreadMetaStore`` may hold legacy ``time.time()`` floats
    written by older Gateway versions. ``/search`` must surface them as
    ISO via ``coerce_iso`` so the frontend's ``new Date(...)`` parser
    does not break.
    """
    app, store, _checkpointer = _build_thread_app()

    async def _seed() -> None:
        # Legacy unix-second float (the literal value from issue #2594).
        await store.aput(
            THREADS_NS,
            "legacy",
            {
                "thread_id": "legacy",
                "status": "idle",
                "created_at": 1777000000.0,
                "updated_at": 1777000000.0,
                "metadata": {},
            },
        )
        # Modern ISO string, slightly later.
        await store.aput(
            THREADS_NS,
            "modern",
            {
                "thread_id": "modern",
                "status": "idle",
                "created_at": "2026-04-27T00:00:00+00:00",
                "updated_at": "2026-04-27T00:00:00+00:00",
                "metadata": {},
            },
        )

    import asyncio

    asyncio.run(_seed())

    with TestClient(app) as client:
        response = client.post("/api/threads/search", json={"limit": 10})

    assert response.status_code == 200, response.text
    items = response.json()
    assert {item["thread_id"] for item in items} == {"legacy", "modern"}
    for item in items:
        assert _ISO_TIMESTAMP_RE.match(item["created_at"]), item
        assert _ISO_TIMESTAMP_RE.match(item["updated_at"]), item


def test_search_threads_returns_pinned_threads_before_newer_unpinned_threads() -> None:
    app, store, _checkpointer = _build_thread_app()

    async def _seed() -> None:
        await store.aput(
            THREADS_NS,
            "newer-unpinned",
            {
                "thread_id": "newer-unpinned",
                "status": "idle",
                "created_at": "2026-07-01T00:00:00+00:00",
                "updated_at": "2026-07-20T00:00:00+00:00",
                "metadata": {},
            },
        )
        await store.aput(
            THREADS_NS,
            "older-pinned",
            {
                "thread_id": "older-pinned",
                "status": "idle",
                "created_at": "2026-06-01T00:00:00+00:00",
                "updated_at": "2026-06-01T00:00:00+00:00",
                "metadata": {THREAD_PINNED_METADATA_KEY: True},
            },
        )

    import asyncio

    asyncio.run(_seed())

    with TestClient(app) as client:
        response = client.post("/api/threads/search", json={"limit": 1})

    assert response.status_code == 200, response.text
    assert [item["thread_id"] for item in response.json()] == ["older-pinned"]


def test_memory_thread_meta_store_writes_iso_on_create() -> None:
    """``MemoryThreadMetaStore.create`` must emit ISO so newly created
    threads serialize correctly without depending on the router's
    ``coerce_iso`` heal path.
    """
    import asyncio

    store = InMemoryStore()
    repo = MemoryThreadMetaStore(store)

    async def _scenario() -> dict:
        await repo.create("fresh", user_id=None, metadata={"a": 1})
        record = (await store.aget(THREADS_NS, "fresh")).value
        return record

    record = asyncio.run(_scenario())
    assert _ISO_TIMESTAMP_RE.match(record["created_at"]), record
    assert _ISO_TIMESTAMP_RE.match(record["updated_at"]), record


def test_get_thread_state_returns_iso_for_legacy_checkpoint_metadata() -> None:
    """Checkpoints written by older Gateway versions stored
    ``created_at`` as a unix-second float in their metadata. The
    ``/state`` endpoint must surface that value as ISO so the frontend's
    ``new Date(...)`` parser does not break — same root cause as the
    thread-record bug fixed in #2594, but on the checkpoint side.
    """
    app, _store, checkpointer = _build_thread_app()
    thread_id = "legacy-state"

    async def _seed() -> None:
        from langgraph.checkpoint.base import empty_checkpoint

        await checkpointer.aput(
            {"configurable": {"thread_id": thread_id, "checkpoint_ns": ""}},
            empty_checkpoint(),
            {"step": -1, "source": "input", "writes": None, "parents": {}, "created_at": 1777252410.411327},
            {},
        )

    import asyncio

    asyncio.run(_seed())

    with TestClient(app) as client:
        response = client.get(f"/api/threads/{thread_id}/state")

    assert response.status_code == 200, response.text
    body = response.json()
    assert _ISO_TIMESTAMP_RE.match(body["created_at"]), body["created_at"]
    assert _ISO_TIMESTAMP_RE.match(body["checkpoint"]["ts"]), body["checkpoint"]


def test_get_thread_history_returns_iso_for_legacy_checkpoint_metadata() -> None:
    """``/history`` walks ``checkpointer.alist`` and emits one entry per
    checkpoint. Each entry's ``created_at`` must come out as ISO even if
    older checkpoints stored a unix-second float in their metadata.
    """
    app, _store, checkpointer = _build_thread_app()
    thread_id = "legacy-history"

    async def _seed() -> None:
        from langgraph.checkpoint.base import empty_checkpoint

        await checkpointer.aput(
            {"configurable": {"thread_id": thread_id, "checkpoint_ns": ""}},
            empty_checkpoint(),
            {"step": -1, "source": "input", "writes": None, "parents": {}, "created_at": 1777252410.411327},
            {},
        )

    import asyncio

    asyncio.run(_seed())

    with TestClient(app) as client:
        response = client.post(f"/api/threads/{thread_id}/history", json={"limit": 10})

    assert response.status_code == 200, response.text
    entries = response.json()
    assert entries, "expected at least one history entry"
    for entry in entries:
        assert _ISO_TIMESTAMP_RE.match(entry["created_at"]), entry


# ── Metadata filter validation at API boundary ────────────────────────────────


def test_search_threads_rejects_invalid_key_at_api_boundary() -> None:
    """Keys that don't match [A-Za-z0-9_-]+ are rejected by the Pydantic
    validator on ThreadSearchRequest.metadata — 422 from both backends.
    """
    app, _store, _checkpointer = _build_thread_app()

    with TestClient(app) as client:
        response = client.post("/api/threads/search", json={"metadata": {"bad;key": "x"}})

    assert response.status_code == 422


def test_search_threads_rejects_unsupported_value_type_at_api_boundary() -> None:
    """Value types outside (None, bool, int, float, str) are rejected."""
    app, _store, _checkpointer = _build_thread_app()

    with TestClient(app) as client:
        response = client.post("/api/threads/search", json={"metadata": {"env": ["a", "b"]}})

    assert response.status_code == 422


def test_search_threads_returns_400_for_backend_invalid_metadata_filter() -> None:
    """If the backend still raises InvalidMetadataFilterError (defense in
    depth), the handler surfaces it as HTTP 400.
    """
    app, _store, _checkpointer = _build_thread_app()
    thread_store = app.state.thread_store

    async def _raise(**kwargs):
        raise InvalidMetadataFilterError("rejected")

    with TestClient(app) as client:
        with patch.object(thread_store, "search", side_effect=_raise):
            response = client.post("/api/threads/search", json={"metadata": {"valid_key": "x"}})

    assert response.status_code == 400
    assert "rejected" in response.json()["detail"]


def test_search_threads_succeeds_with_valid_metadata() -> None:
    """Sanity check: valid metadata passes through without error."""
    app, _store, _checkpointer = _build_thread_app()

    with TestClient(app) as client:
        response = client.post("/api/threads/search", json={"metadata": {"env": "prod"}})

    assert response.status_code == 200


async def _seed_branch_checkpoint(
    app: FastAPI,
    checkpointer: InMemorySaver,
    thread_id: str,
    messages: list[dict],
    *,
    title: str = "Source thread",
    metadata: dict | None = None,
) -> str:
    from langgraph.checkpoint.base import empty_checkpoint, uuid6

    if await app.state.thread_store.get(thread_id) is None:
        await app.state.thread_store.create(thread_id, display_name=title, metadata=metadata or {})

    checkpoint = empty_checkpoint()
    channel_version = str(len(messages))
    checkpoint["id"] = str(uuid6())
    checkpoint["channel_values"] = {
        "messages": messages,
        "title": title,
    }
    checkpoint["channel_versions"] = {
        "messages": channel_version,
        "title": channel_version,
    }
    checkpoint_metadata = {
        "source": "loop",
        "step": len(messages),
        "created_at": "2026-07-01T00:00:00Z",
        **(metadata or {}),
    }
    config = await checkpointer.aput(
        {"configurable": {"thread_id": thread_id, "checkpoint_ns": ""}},
        checkpoint,
        checkpoint_metadata,
        {"messages": channel_version, "title": channel_version},
    )
    return config["configurable"]["checkpoint_id"]


def test_branch_thread_creates_checkpoint_from_assistant_turn(tmp_path) -> None:
    import asyncio

    from vassilflow.runtime.thread_lifecycle import (
        ThreadBranched,
        ThreadLifecycleDispatcher,
    )
    from vassilflow.runtime.user_context import get_effective_user_id

    app, _store, checkpointer = _build_thread_app()
    branch_events: list[ThreadBranched] = []

    class _LifecycleRecorder:
        key = "test.recording"

        async def on_thread_deleted(self, _event) -> None:
            return None

        async def on_thread_branched(self, event: ThreadBranched) -> None:
            branch_events.append(event)

    app.state.thread_lifecycle_dispatcher = ThreadLifecycleDispatcher((_LifecycleRecorder(),))
    paths = Paths(tmp_path)
    user_id = get_effective_user_id()
    source_user_data = paths.sandbox_user_data_dir("thread-source", user_id=user_id)
    source_user_data.mkdir(parents=True)
    (source_user_data / "notes.txt").write_text("source workspace", encoding="utf-8")

    messages = [
        {"id": "human-1", "type": "human", "content": "Research VassilFlow"},
        {"id": "ai-1", "type": "ai", "content": "Initial answer"},
    ]
    parent_checkpoint_id = asyncio.run(_seed_branch_checkpoint(app, checkpointer, "thread-source", messages, title="Research thread"))

    with patch("app.gateway.routers.threads.get_paths", return_value=paths):
        with TestClient(app) as client:
            response = client.post(
                "/api/threads/thread-source/branches",
                json={"message_id": "ai-1", "title": "Branch: refined research"},
            )
            assert response.status_code == 200, response.text
            body = response.json()
            branch_id = body["thread_id"]
            state = client.get(f"/api/threads/{branch_id}/state")

    assert body["parent_thread_id"] == "thread-source"
    assert body["parent_checkpoint_id"] == parent_checkpoint_id
    assert body["branched_from_message_id"] == "ai-1"
    assert body["workspace_clone_mode"] == "current_thread_best_effort"
    assert len(branch_events) == 1
    assert branch_events[0].source_thread_id == "thread-source"
    assert branch_events[0].target_thread_id == branch_id
    assert branch_events[0].workspace_clone_mode == ("current_thread_best_effort")
    assert state.status_code == 200, state.text
    assert [message["id"] for message in state.json()["values"]["messages"]] == ["human-1", "ai-1"]
    assert (paths.sandbox_user_data_dir(branch_id, user_id=user_id) / "notes.txt").read_text(encoding="utf-8") == "source workspace"


def test_branch_thread_rejects_non_assistant_message() -> None:
    import asyncio

    app, _store, checkpointer = _build_thread_app()
    messages = [
        {"id": "human-1", "type": "human", "content": "Hello"},
        {"id": "ai-1", "type": "ai", "content": "Hi"},
    ]
    asyncio.run(_seed_branch_checkpoint(app, checkpointer, "thread-source", messages))

    with TestClient(app) as client:
        response = client.post("/api/threads/thread-source/branches", json={"message_id": "human-1"})

    assert response.status_code == 409
    assert "can no longer be branched" in response.json()["detail"]


def test_branch_thread_rejects_turn_with_visible_future_messages() -> None:
    import asyncio

    app, _store, checkpointer = _build_thread_app()
    messages = [
        {"id": "human-1", "type": "human", "content": "First"},
        {"id": "ai-1", "type": "ai", "content": "First answer"},
        {"id": "human-2", "type": "human", "content": "Follow up"},
        {"id": "ai-2", "type": "ai", "content": "Second answer"},
    ]
    asyncio.run(_seed_branch_checkpoint(app, checkpointer, "thread-source", messages))

    with TestClient(app) as client:
        response = client.post("/api/threads/thread-source/branches", json={"message_id": "ai-1"})

    assert response.status_code == 409


def test_branch_thread_skips_workspace_clone_for_historical_turn(tmp_path) -> None:
    import asyncio

    from vassilflow.runtime.user_context import get_effective_user_id

    app, _store, checkpointer = _build_thread_app()
    paths = Paths(tmp_path)
    user_id = get_effective_user_id()
    source_user_data = paths.sandbox_user_data_dir("thread-source", user_id=user_id)
    source_user_data.mkdir(parents=True)
    (source_user_data / "later.txt").write_text("created after first turn", encoding="utf-8")

    first_turn = [
        {"id": "human-1", "type": "human", "content": "First"},
        {"id": "ai-1", "type": "ai", "content": "First answer"},
    ]
    later_turn = [
        *first_turn,
        {"id": "human-2", "type": "human", "content": "Follow up"},
        {"id": "ai-2", "type": "ai", "content": "Second answer"},
    ]
    parent_checkpoint_id = asyncio.run(_seed_branch_checkpoint(app, checkpointer, "thread-source", first_turn))
    asyncio.run(_seed_branch_checkpoint(app, checkpointer, "thread-source", later_turn))

    with patch("app.gateway.routers.threads.get_paths", return_value=paths):
        with TestClient(app) as client:
            response = client.post("/api/threads/thread-source/branches", json={"message_id": "ai-1"})
            assert response.status_code == 200, response.text
            body = response.json()
            branch_id = body["thread_id"]
            state = client.get(f"/api/threads/{branch_id}/state")

    assert body["parent_checkpoint_id"] == parent_checkpoint_id
    assert body["workspace_clone_mode"] == "skipped_historical_turn"
    assert state.status_code == 200, state.text
    assert [message["id"] for message in state.json()["values"]["messages"]] == ["human-1", "ai-1"]
    assert not paths.sandbox_user_data_dir(branch_id, user_id=user_id).exists()


# ── update_thread_state: each call inserts a new checkpoint (regression) ───────


def test_update_thread_state_inserts_new_checkpoint_each_call() -> None:
    """Each ``POST /state`` must INSERT a distinct, time-ordered checkpoint.

    Regression for the in-place REPLACE bug: before the fix the new
    checkpoint reused the previous checkpoint["id"], so InMemorySaver/SQLite
    overwrote the existing row and history never grew. The fix assigns a
    fresh uuid6 to checkpoint["id"] before aput.
    """
    app, _store, checkpointer = _build_thread_app()

    with TestClient(app) as client:
        created = client.post("/api/threads", json={"metadata": {}})
        assert created.status_code == 200, created.text
        thread_id = created.json()["thread_id"]

        r1 = client.post(f"/api/threads/{thread_id}/state", json={"values": {"title": "First"}})
        assert r1.status_code == 200, r1.text
        r2 = client.post(f"/api/threads/{thread_id}/state", json={"values": {"title": "Second"}})
        assert r2.status_code == 200, r2.text

    import asyncio

    async def _collect():
        return [cp async for cp in checkpointer.alist({"configurable": {"thread_id": thread_id}})]

    history = asyncio.run(_collect())

    # 1 empty checkpoint from create_thread + 1 per update call.
    assert len(history) >= 3, f"expected >=3 checkpoints, got {len(history)}"

    ids = [cp.config["configurable"]["checkpoint_id"] for cp in history]
    assert len(ids) == len(set(ids)), f"duplicate checkpoint ids: {ids}"
    # alist() returns newest-first; uuid6 is time-ordered so newest > oldest.
    assert ids[0] > ids[-1], f"checkpoint ids not time-ordered (uuid4 instead of uuid6?): {ids}"

    # aput must PRESERVE the endpoint-assigned checkpoint["id"], not mint its own
    # and discard the payload's. If it generated a fresh id internally the fix
    # would be a no-op (the bug would never have existed). Assert the id returned
    # in each response round-tripped into the persisted history, and that the two
    # update writes kept the endpoint's uuid6 time-ordering through aput.
    resp_ids = [r1.json()["checkpoint_id"], r2.json()["checkpoint_id"]]
    assert all(cid is not None for cid in resp_ids), f"response missing checkpoint_id: {resp_ids}"
    assert set(resp_ids) <= set(ids), f"aput discarded endpoint-assigned id: returned {resp_ids}, stored {ids}"
    assert resp_ids[1] > resp_ids[0], f"endpoint-assigned uuid6 not preserved/ordered through aput: {resp_ids}"


def test_archive_search_filter_and_restore_through_api():
    app, store, _ = _build_thread_app()

    async def seed():
        for name, metadata in [("active", {}), ("archived", {"vassilflow_archived": True})]:
            await store.aput(THREADS_NS, name, {"metadata": metadata, "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z"})

    asyncio.run(seed())
    with TestClient(app) as client:
        active = client.post("/api/threads/search", json={"archived": False, "limit": 1})
        assert active.status_code == 200
        assert [r["thread_id"] for r in active.json()] == ["active"]
        archived = client.post("/api/threads/search", json={"archived": True})
        assert [r["thread_id"] for r in archived.json()] == ["archived"]
        assert len(client.post("/api/threads/search", json={}).json()) == 2
        restored = client.patch("/api/threads/archived", json={"metadata": {"vassilflow_archived": False}})
        assert restored.status_code == 200
        assert client.post("/api/threads/search", json={"archived": True}).json() == []


@pytest.mark.parametrize("value", ["true", 1, None, {}])
def test_archive_patch_rejects_non_boolean(value):
    app, _, _ = _build_thread_app()
    with TestClient(app) as client:
        result = client.patch("/api/threads/invalid", json={"metadata": {"vassilflow_archived": value}})
    assert result.status_code == 422


def test_archived_chat_keeps_original_link_and_artifact_download(tmp_path, monkeypatch):
    from app.gateway.routers import artifacts

    app, store, _ = _build_thread_app()
    app.include_router(artifacts.router)
    artifact = tmp_path / "report.txt"
    artifact.write_text("Completed report", encoding="utf-8")
    monkeypatch.setattr(artifacts, "resolve_thread_virtual_path", lambda *args, **kwargs: artifact)

    async def seed():
        await store.aput(THREADS_NS, "report", {"metadata": {}, "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z"})

    asyncio.run(seed())
    with TestClient(app) as client:
        response = client.patch("/api/threads/report", json={"metadata": {"vassilflow_archived": True}})
        assert response.status_code == 200
        assert client.get("/api/threads/report").status_code == 200
        download = client.get("/api/threads/report/artifacts/mnt/user-data/outputs/report.txt?download=true")
        assert download.status_code == 200
        assert download.text == "Completed report"
        assert "attachment" in download.headers["content-disposition"]
    assert artifact.read_text(encoding="utf-8") == "Completed report"


def test_archive_patch_cannot_modify_another_users_thread():
    app, store, _ = _build_thread_app()
    app.state.thread_store = MemoryThreadMetaStore(store)

    async def seed():
        await store.aput(THREADS_NS, "private", {"user_id": "someone-else", "metadata": {}})

    asyncio.run(seed())
    with TestClient(app) as client:
        response = client.patch("/api/threads/private", json={"metadata": {"vassilflow_archived": True}})
        assert response.status_code == 404
    assert asyncio.run(store.aget(THREADS_NS, "private")).value["metadata"] == {}
