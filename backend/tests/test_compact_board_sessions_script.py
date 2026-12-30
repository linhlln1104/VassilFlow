"""The one-time tool that copies a database without the finished steps of board sessions."""

from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "compact_board_sessions.py"


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("compact_board_sessions", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _session(conn: sqlite3.Connection, thread_id: str, role: str | None) -> None:
    """Two runs of three steps each."""
    conn.execute("INSERT INTO threads_meta VALUES (?, ?)", (thread_id, json.dumps({"work_board_role": role} if role else {})))
    parent = None
    for number, source in enumerate(["input", "loop", "loop", "loop"] * 2):
        cp_id = f"{thread_id}-{number}"
        conn.execute("INSERT INTO checkpoints VALUES (?, '', ?, ?, 'msgpack', ?, ?)", (thread_id, cp_id, parent, b"x" * 50_000, json.dumps({"source": source, "step": number - 1}).encode()))
        conn.execute("INSERT INTO writes VALUES (?, '', ?, 'task', '', 0, 'messages', 'msgpack', ?)", (thread_id, cp_id, b"w"))
        parent = cp_id


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "vassilflow.db"
    conn = sqlite3.connect(path)
    conn.executescript("""
        PRAGMA journal_mode = WAL;
        CREATE TABLE checkpoints (thread_id TEXT NOT NULL, checkpoint_ns TEXT NOT NULL DEFAULT '', checkpoint_id TEXT NOT NULL, parent_checkpoint_id TEXT, type TEXT, checkpoint BLOB, metadata BLOB,
            PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id));
        CREATE TABLE writes (thread_id TEXT NOT NULL, checkpoint_ns TEXT NOT NULL DEFAULT '', checkpoint_id TEXT NOT NULL, task_id TEXT NOT NULL, task_path TEXT NOT NULL DEFAULT '', idx INTEGER NOT NULL,
            channel TEXT NOT NULL, type TEXT, value BLOB, PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx));
        CREATE TABLE threads_meta (thread_id VARCHAR PRIMARY KEY, metadata_json JSON);
        CREATE INDEX ix_meta ON threads_meta (metadata_json);
        CREATE VIRTUAL TABLE search USING fts5(docid UNINDEXED, normalized, tokenize='trigram');
        INSERT INTO search (rowid, docid, normalized) VALUES (7, 'd1', 'hello world');
        CREATE TABLE counted (id INTEGER PRIMARY KEY AUTOINCREMENT, x);
        INSERT INTO counted (x) VALUES (1), (2);
        DELETE FROM counted WHERE id = 2;
        CREATE TABLE plain (k TEXT PRIMARY KEY, v) WITHOUT ROWID;
        INSERT INTO plain VALUES ('b', x'00ff'), ('a', NULL);
    """)
    _session(conn, "work", "home")
    _session(conn, "review", "review")
    _session(conn, "chat", None)
    conn.commit()
    conn.close()
    return path


def _all(path, sql):
    conn = sqlite3.connect(path)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def test_the_copy_leaves_out_only_the_finished_steps_of_board_sessions(tool, database, tmp_path, capsys):
    old, new = database.read_bytes(), tmp_path / "new.db"
    assert tool.main([str(database)]) == 0
    assert "2 sessions hold 16 checkpoints; 6 stay and 10 are left out." in capsys.readouterr().out
    assert not new.exists()

    assert tool.main([str(database), "--write", str(new)]) == 0
    assert database.read_bytes() == old and sorted(p.name for p in tmp_path.iterdir()) == ["new.db", "vassilflow.db"]
    assert new.stat().st_size < database.stat().st_size * 0.8
    kept = "SELECT checkpoint_id, parent_checkpoint_id FROM checkpoints WHERE thread_id = 'work' ORDER BY 1"
    assert _all(new, kept) == [("work-0", None), ("work-3", "work-0"), ("work-7", "work-3")]
    assert _all(new, "SELECT thread_id, count(*) FROM writes GROUP BY 1") == [("chat", 8), ("review", 3), ("work", 3)]
    for same in (
        "SELECT * FROM checkpoints WHERE thread_id = 'chat'",
        "SELECT * FROM threads_meta",
        "SELECT rowid, docid FROM search WHERE search MATCH 'world'",
        "SELECT * FROM sqlite_sequence",
        "SELECT * FROM plain",
        "PRAGMA journal_mode",
    ):
        assert _all(new, same) == _all(database, same)

    # The new file has nothing to leave out, and is never written over.
    assert tool.main([str(new)]) == 0 and "0 sessions" in capsys.readouterr().out
    assert tool.main([str(database), "--write", str(new)]) == 1 and "exists already" in capsys.readouterr().err


def test_a_database_in_use_or_with_an_unknown_index_is_refused(tool, database, tmp_path, capsys):
    new, gateway = tmp_path / "new.db", sqlite3.connect(database)
    try:
        gateway.execute("SELECT count(*) FROM plain").fetchone()
        assert tool.main([str(database), "--write", str(new)]) == 1
        assert "Stop the Gateway first" in capsys.readouterr().err
        gateway.execute("CREATE VIRTUAL TABLE outside USING fts5(normalized, content='plain')")
        gateway.commit()
    finally:
        gateway.close()
    assert tool.main([str(database), "--write", str(new)]) == 1
    assert "outside is of a kind that this tool cannot copy" in capsys.readouterr().err
    assert [p.name for p in tmp_path.iterdir()] == ["vassilflow.db"]


def test_a_copy_that_differs_never_gets_its_name(tool, database, tmp_path, monkeypatch, capsys):
    copy = tool._copy

    def damaged(conn, found):
        copy(conn, found)
        conn.execute(damage)

    monkeypatch.setattr(tool, "_copy", damaged)
    for damage, why in (
        ("UPDATE main.plain SET v = 1 WHERE k = 'a'", "The table plain differs"),
        ("DELETE FROM main.checkpoints WHERE checkpoint_id = 'work-7'", "a session lost its newest checkpoint"),
        ("UPDATE main.checkpoints SET parent_checkpoint_id = 'work-5' WHERE checkpoint_id = 'work-7'", "points at one that is gone"),
        ("DROP INDEX main.ix_meta", "other tables or indexes"),
    ):
        assert tool.main([str(database), "--write", str(tmp_path / "new.db")]) == 1
        assert why in capsys.readouterr().err
        assert [p.name for p in tmp_path.iterdir()] == ["vassilflow.db"]
