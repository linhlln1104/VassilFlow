#!/usr/bin/env python
"""Write a copy of the SQLite database without the finished steps of the work board's sessions.

Until ``work_board.keep_session_steps`` was added, an agent's session on the work
board kept its whole conversation once per step. The board now keeps only the
states between runs. This tool does the same once for older sessions, with the
same rule (``app.gateway.checkpoint_retention.run_boundaries``).

- The database is only read. Everything goes to a new file, because deleting rows
  makes a SQLite file no smaller. The old file is your backup.
- Without ``--write`` it only reports. Both ways read the whole database once.
- ``--write`` needs the Gateway stopped, and says so when the file is in use.
- The new file gets its name only after it was compared with the old one.
- Chats and every other table are copied as they are.

Usage (from the repository root)::

    uv run --no-sync --project backend python backend/scripts/compact_board_sessions.py DATABASE [--write NEW_FILE]

To use the new file, rename the old one and give the new one its name while the
Gateway is stopped.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
from collections.abc import Iterator
from itertools import zip_longest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.gateway.checkpoint_retention import StepLink, run_boundaries  # noqa: E402
from vassilflow.persistence.thread_meta.base import THREAD_BOARD_ROLE_METADATA_KEY  # noqa: E402

_STATE_TABLES = ("checkpoints", "writes")


class CompactError(Exception):
    """The database cannot be compacted as it is; nothing was changed."""


def _uri(path: Path, mode: str) -> str:
    return f"{path.resolve().as_uri()}?mode={mode}"


def _name(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def check_unused(database: Path) -> None:
    """Fail while any program has the database open, also one that does nothing with it right now."""
    conn = sqlite3.connect(_uri(database, "rw"), uri=True, timeout=0, isolation_level=None)
    try:
        conn.execute("PRAGMA locking_mode = EXCLUSIVE")
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("ROLLBACK")
    except sqlite3.OperationalError as exc:
        raise CompactError(f"{database} is in use ({exc}). Stop the Gateway first.") from exc
    finally:
        conn.close()


def _tidy(database: Path) -> None:
    """Remove the empty side files that reading a database in WAL mode leaves behind."""
    conn = sqlite3.connect(_uri(database, "rw"), uri=True, isolation_level=None)
    try:
        conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
    finally:
        conn.close()


def plan(conn: sqlite3.Connection, schema: str = "main") -> dict[str, tuple[int, dict[str, str | None]]]:
    """Per board session with steps to leave out: its number of checkpoints, and those to keep with their parents."""
    sessions = [row[0] for row in conn.execute(f"SELECT thread_id FROM {schema}.threads_meta WHERE json_extract(metadata_json, ?) IS NOT NULL ORDER BY thread_id", (f'$."{THREAD_BOARD_ROLE_METADATA_KEY}"',))]
    found = {}
    for done, thread_id in enumerate(sessions, 1):
        print(f"\rReading session {done} of {len(sessions)}", end="", file=sys.stderr, flush=True)
        if conn.execute(f"SELECT 1 FROM {schema}.checkpoints WHERE thread_id = ? AND checkpoint_ns != '' LIMIT 1", (thread_id,)).fetchone():
            continue
        rows = conn.execute(f"SELECT checkpoint_id, parent_checkpoint_id, metadata FROM {schema}.checkpoints WHERE thread_id = ?", (thread_id,))
        links = {cp_id: StepLink.of(parent, json.loads(metadata) if metadata else None) for cp_id, parent, metadata in rows}
        kept = run_boundaries(links)
        if kept is not None and len(kept) < len(links):
            found[thread_id] = (len(links), kept)
    print(file=sys.stderr)
    return found


def report(found: dict[str, tuple[int, dict[str, str | None]]]) -> str:
    total, kept = sum(n for n, _ in found.values()), sum(len(k) for _, k in found.values())
    return f"{len(found)} sessions hold {total} checkpoints; {kept} stay and {total - kept} are left out."


def _tables(conn: sqlite3.Connection) -> list[tuple[str, str, bool, bool]]:
    """(name, SQL, is a search index, has row IDs) of every table to copy."""
    tables = []
    kinds = {name: (kind, bool(without)) for name, kind, without in conn.execute("SELECT name, type, wr FROM pragma_table_list WHERE schema = 'old'")}
    for name, sql in conn.execute("SELECT name, sql FROM old.sqlite_master WHERE type = 'table' ORDER BY rowid").fetchall():
        kind, without_rowid = kinds[name]
        if kind == "shadow" or name.startswith("sqlite_"):
            continue
        if kind == "virtual" and (not re.search(r"\busing\s+fts5\b", sql, re.I) or re.search(r"\bcontent\s*=", sql, re.I)):
            raise CompactError(f"The table {name} is of a kind that this tool cannot copy: {sql}")
        tables.append((name, sql, kind == "virtual", not without_rowid))
    return tables


def _columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [row[0] for row in conn.execute("SELECT name FROM pragma_table_xinfo(?, 'old') WHERE hidden = 0", (table,))]


def _rows(conn: sqlite3.Connection, schema: str, table: str, columns: str, order: str) -> Iterator[tuple[Any, ...]]:
    return conn.execute(f"SELECT {columns} FROM {schema}.{_name(table)}{order}")


def _copy(conn: sqlite3.Connection, found: dict[str, tuple[int, dict[str, str | None]]]) -> None:
    conn.execute("CREATE TEMP TABLE cut (thread_id TEXT PRIMARY KEY)")
    conn.execute("CREATE TEMP TABLE kept (thread_id TEXT, checkpoint_id TEXT, parent TEXT, PRIMARY KEY (thread_id, checkpoint_id))")
    conn.executemany("INSERT INTO cut VALUES (?)", [(thread_id,) for thread_id in found])
    conn.executemany("INSERT INTO kept VALUES (?, ?, ?)", [(thread_id, cp_id, parent) for thread_id, (_, kept) in found.items() for cp_id, parent in kept.items()])
    for name, sql, search, has_rowid in _tables(conn):
        conn.execute(sql)
        columns = [_name(column) for column in _columns(conn, name)]
        target, order = ", ".join(columns), " ORDER BY rowid" if has_rowid else ""
        if name in _STATE_TABLES:
            source = ", ".join("k.parent" if name == "checkpoints" and column == '"parent_checkpoint_id"' else f"o.{column}" for column in columns)
            conn.execute(f"INSERT INTO main.{name} ({target}) SELECT {target} FROM old.{name} WHERE thread_id NOT IN (SELECT thread_id FROM cut){order}")
            conn.execute(f"INSERT INTO main.{name} ({target}) SELECT {source} FROM kept k CROSS JOIN old.{name} o ON o.thread_id = k.thread_id AND o.checkpoint_ns = '' AND o.checkpoint_id = k.checkpoint_id")
            continue
        if search:
            target = f"rowid, {target}"
        conn.execute(f"INSERT INTO main.{_name(name)} ({target}) SELECT {target} FROM old.{_name(name)}{order}")
    if conn.execute("SELECT 1 FROM old.sqlite_master WHERE name = 'sqlite_sequence'").fetchone():
        conn.execute("DELETE FROM main.sqlite_sequence")
        conn.execute("INSERT INTO main.sqlite_sequence SELECT * FROM old.sqlite_sequence")
    for (sql,) in conn.execute("SELECT sql FROM old.sqlite_master WHERE type IN ('index', 'trigger', 'view') AND sql IS NOT NULL ORDER BY type = 'trigger', rowid").fetchall():
        conn.execute(sql)


def _compare(conn: sqlite3.Connection, found: dict[str, tuple[int, dict[str, str | None]]]) -> None:
    """Fail unless the new file is the old one without the steps that were left out."""

    def one(sql: str) -> Any:
        return conn.execute(sql).fetchone()[0]

    if (state := one("PRAGMA main.integrity_check")) != "ok":
        raise CompactError(f"The new file is damaged: {state}")
    schema = "SELECT type, name, tbl_name, sql FROM {}.sqlite_master WHERE name NOT LIKE 'sqlite_stat%' ORDER BY type, name"
    if conn.execute(schema.format("main")).fetchall() != conn.execute(schema.format("old")).fetchall():
        raise CompactError("The new file has other tables or indexes")
    for name, _, search, has_rowid in _tables(conn):
        if name in _STATE_TABLES:
            continue
        columns = ", ".join(_name(column) for column in _columns(conn, name))
        columns, order = f"rowid, {columns}" if search else columns, " ORDER BY rowid" if has_rowid else ""
        if any(new != old for new, old in zip_longest(_rows(conn, "main", name, columns, order), _rows(conn, "old", name, columns, order))):
            raise CompactError(f"The table {name} differs")
    left_out = sum(total - len(kept) for total, kept in found.values())
    checks = {
        "a checkpoint is missing": one("SELECT count(*) FROM main.checkpoints") == one("SELECT count(*) FROM old.checkpoints") - left_out,
        "a checkpoint differs": one("SELECT count(*) FROM main.checkpoints")
        == one("SELECT count(*) FROM main.checkpoints n JOIN old.checkpoints o USING (thread_id, checkpoint_ns, checkpoint_id) WHERE n.checkpoint IS o.checkpoint AND n.metadata IS o.metadata AND n.type IS o.type"),
        "a session lost its newest checkpoint": not one(
            "SELECT count(*) FROM (SELECT thread_id, checkpoint_ns, max(checkpoint_id) FROM old.checkpoints GROUP BY 1, 2 EXCEPT SELECT thread_id, checkpoint_ns, max(checkpoint_id) FROM main.checkpoints GROUP BY 1, 2)"
        ),
        "a checkpoint points at one that is gone": not one(
            "SELECT count(*) FROM main.checkpoints n JOIN cut USING (thread_id) WHERE n.parent_checkpoint_id IS NOT NULL"
            " AND NOT EXISTS (SELECT 1 FROM main.checkpoints p WHERE p.thread_id = n.thread_id AND p.checkpoint_ns = n.checkpoint_ns AND p.checkpoint_id = n.parent_checkpoint_id)"
        ),
        "a chat's checkpoint has another parent": not one(
            "SELECT count(*) FROM main.checkpoints n JOIN old.checkpoints o USING (thread_id, checkpoint_ns, checkpoint_id) WHERE n.parent_checkpoint_id IS NOT o.parent_checkpoint_id AND n.thread_id NOT IN (SELECT thread_id FROM cut)"
        ),
        "a pending write is missing": one("SELECT count(*) FROM main.writes")
        == one("SELECT count(*) FROM old.writes o WHERE o.thread_id NOT IN (SELECT thread_id FROM cut) OR EXISTS (SELECT 1 FROM kept k WHERE k.thread_id = o.thread_id AND k.checkpoint_id = o.checkpoint_id)"),
    }
    if wrong := [what for what, right in checks.items() if not right]:
        raise CompactError("The new file is not complete: " + "; ".join(wrong))


def compact(database: Path, new_file: Path) -> str:
    """Write the compacted copy and return a report; a failure leaves no new file."""
    if new_file.exists():
        raise CompactError(f"{new_file} exists already")
    partial = new_file.with_name(new_file.name + ".partial")
    if partial.exists():
        raise CompactError(f"{partial} is left from an earlier try. Delete it first.")
    check_unused(database)
    before = (database.stat().st_size, database.stat().st_mtime_ns)
    try:
        conn = sqlite3.connect(_uri(partial, "rwc"), uri=True, isolation_level=None)
        try:
            conn.execute("ATTACH ? AS old", (_uri(database, "ro"),))
            for pragma in ("page_size", "auto_vacuum", "user_version", "application_id"):
                conn.execute(f"PRAGMA main.{pragma} = {conn.execute(f'PRAGMA old.{pragma}').fetchone()[0]}")
            journal = conn.execute("PRAGMA old.journal_mode").fetchone()[0]
            found = plan(conn, "old")
            conn.execute("BEGIN")
            _copy(conn, found)
            conn.execute("COMMIT")
            _compare(conn, found)
            conn.execute(f"PRAGMA main.journal_mode = {journal}")
        finally:
            conn.close()
        check_unused(database)
        if (database.stat().st_size, database.stat().st_mtime_ns) != before:
            raise CompactError(f"{database} was changed in the meantime. Stop the Gateway and try again.")
        os.rename(partial, new_file)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    finally:
        _tidy(database)
    return f"{report(found)}\n{database}: {before[0] / 1e6:.1f} MB, not changed\n{new_file}: {new_file.stat().st_size / 1e6:.1f} MB, compared with it"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Copy the database without the finished steps of the work board's sessions.")
    parser.add_argument("database", type=Path, help="The SQLite file, vassilflow.db")
    parser.add_argument("--write", type=Path, metavar="NEW_FILE", help="Write the smaller copy here; without it the tool only reports")
    args = parser.parse_args(argv)
    try:
        if not args.database.is_file():
            raise CompactError(f"{args.database} does not exist")
        if args.write is not None:
            print(compact(args.database, args.write))
            return 0
        conn = sqlite3.connect(_uri(args.database, "ro"), uri=True, isolation_level=None)
        try:
            print(report(plan(conn)))
        finally:
            conn.close()
        return 0
    except (CompactError, sqlite3.Error, OSError) as exc:
        print(f"Nothing was changed. {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
