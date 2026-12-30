"""SQL repositories for the work board.

Every method takes the owner explicitly: the board service also runs outside a
request (background steps, the startup sweep), where no user context is bound.
A foreign row is indistinguishable from a missing one.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from vassilflow.persistence.work_board.model import AgentTeamRow, WorkItemRow
from vassilflow.utils.time import coerce_iso

WORK_ITEM_STATUSES = ("backlog", "todo", "in_progress", "in_review", "blocked", "done", "cancelled")
PRIORITIES = ("urgent", "high", "medium", "low")
ASSIGNEE_KINDS = ("agent", "team", "user")
# Columns a caller may change; identity, owner and number never change.
_ITEM_FIELDS = frozenset(
    {
        "title",
        "description",
        "project_id",
        "status",
        "priority",
        "position",
        "assignee_kind",
        "assignee",
        "reviewer_agent",
        "source_thread_id",
        "home_thread_id",
        "phase",
        "waiting_on",
        "blocked_reason",
        "active",
        "review_round",
        "history",
        "acceptance",
        "model_name",
        "depends_on",
    }
)
_TEAM_FIELDS = frozenset({"name", "description", "lead_agent", "reviewer_agent", "members"})
_NUMBER_RETRIES = 5


async def _begin_immediate_if_sqlite(session: AsyncSession) -> None:
    if session.get_bind().dialect.name == "sqlite":
        await session.execute(text("BEGIN IMMEDIATE"))


def _to_dict(row: Any) -> dict[str, Any]:
    data = row.to_dict()
    for key in ("created_at", "updated_at"):
        if isinstance(data.get(key), datetime):
            data[key] = coerce_iso(data[key])
    return data


class WorkItemRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sf = session_factory

    @staticmethod
    def _plan_rows(parent: WorkItemRow, subtasks: Sequence[Mapping[str, Any]], *, number: int, position: float, now: datetime) -> list[WorkItemRow]:
        """Rows for a plan. ``after`` holds the 1-based numbers of the entries a subtask waits for."""
        ids = [uuid.uuid4().hex for _ in subtasks]
        rows = []
        for index, entry in enumerate(subtasks, 1):
            fields = {key: value for key, value in entry.items() if key != "after"}
            after = entry.get("after")
            rows.append(
                WorkItemRow(
                    id=ids[index - 1],
                    user_id=parent.user_id,
                    number=number + index,
                    parent_id=parent.id,
                    position=position + index,
                    created_at=now,
                    updated_at=now,
                    depends_on=None if after is None else [ids[n - 1] for n in after],
                    **{"project_id": parent.project_id, "priority": parent.priority, "status": "todo", "history": [], **fields},
                )
            )
        return rows

    @staticmethod
    def _check_plan(subtasks: Sequence[Mapping[str, Any]]) -> None:
        for fields in subtasks:
            unknown = set(fields) - _ITEM_FIELDS - {"after"}
            if unknown:
                raise ValueError(f"Unknown work item fields: {sorted(unknown)}")

    async def create(self, *, user_id: str, title: str, subtasks: Sequence[Mapping[str, Any]] = (), noted_on: str | None = None, note: Callable[[dict[str, Any]], Mapping[str, Any]] | None = None, **fields: Any) -> dict[str, Any]:
        """Add an item, with its ``subtasks`` in the same transaction; see ``write_plan`` for their form.

        With ``noted_on``, the entry that ``note`` makes of the new item joins the
        history of that other item, in the same transaction too. Raises
        ``LookupError`` when the other item is missing or foreign.
        """
        unknown = set(fields) - _ITEM_FIELDS - {"parent_id"}
        if unknown:
            raise ValueError(f"Unknown work item fields: {sorted(unknown)}")
        self._check_plan(subtasks)
        for attempt in range(_NUMBER_RETRIES):
            async with self._sf() as session:
                await _begin_immediate_if_sqlite(session)
                number = ((await session.execute(select(func.max(WorkItemRow.number)).where(WorkItemRow.user_id == user_id))).scalar() or 0) + 1
                now = datetime.now(UTC)
                defaults = {"status": "backlog", "priority": "medium", "position": float(number), "review_round": 0, "history": []}
                row = WorkItemRow(id=uuid.uuid4().hex, user_id=user_id, number=number, title=title, created_at=now, updated_at=now, **{**defaults, **fields, "description": fields.get("description") or ""})
                if noted_on is not None and note is not None:
                    other = await session.get(WorkItemRow, noted_on, with_for_update=True)
                    if other is None or other.user_id != user_id:
                        raise LookupError(f"Work item {noted_on} is gone")
                    other.history = [*(other.history or []), {"at": coerce_iso(now), **note(_to_dict(row))}]
                    other.updated_at = now
                session.add_all([row, *self._plan_rows(row, subtasks, number=number, position=0.0, now=now)])
                try:
                    await session.commit()
                except IntegrityError:
                    # Two creators read the same maximum (PostgreSQL); take the next one.
                    if attempt == _NUMBER_RETRIES - 1:
                        raise
                    continue
                await session.refresh(row)
                return _to_dict(row)
        raise RuntimeError("unreachable")

    async def write_plan(
        self, parent_id: str, *, user_id: str, subtasks: Sequence[Mapping[str, Any]], replaces: Collection[str] = (), forget: bool = False, parent_fields: Mapping[str, Any] | None = None, waiting_on: str | None = None
    ) -> list[dict[str, Any]] | None:
        """Add ``subtasks`` after the parent's existing ones, all or none.

        The open subtasks in ``replaces`` are cancelled in the same transaction,
        or deleted with ``forget``. A stop or a crash therefore never leaves half
        a plan, which a later start would run to the end and report as done.
        ``after`` in a subtask holds the 1-based numbers of the entries in this
        plan it waits for; it is stored as their IDs in ``depends_on``.
        ``parent_fields`` change the parent as well. With ``waiting_on`` the plan
        applies only while the parent waits for that. Returns the new subtasks,
        or None when the parent is missing, foreign or no longer waiting.
        """
        self._check_plan([*subtasks, parent_fields or {}])
        for attempt in range(_NUMBER_RETRIES):
            async with self._sf() as session:
                await _begin_immediate_if_sqlite(session)
                parent = await session.get(WorkItemRow, parent_id, with_for_update=True)
                if parent is None or parent.user_id != user_id or (waiting_on is not None and parent.waiting_on != waiting_on):
                    return None
                now = datetime.now(UTC)
                for key, value in (parent_fields or {}).items():
                    setattr(parent, key, value)
                    parent.updated_at = now
                number = (await session.execute(select(func.max(WorkItemRow.number)).where(WorkItemRow.user_id == user_id))).scalar() or 0
                siblings = (await session.execute(select(WorkItemRow).where(WorkItemRow.parent_id == parent_id, WorkItemRow.user_id == user_id))).scalars().all()
                last = max((row.position for row in siblings), default=0.0)
                for row in siblings:
                    if row.id not in replaces:
                        continue
                    if forget:
                        await session.delete(row)
                    elif row.status not in ("done", "cancelled"):
                        row.status, row.phase, row.waiting_on = "cancelled", None, None
                        row.history = [*(row.history or []), {"at": coerce_iso(now), "kind": "replaced"}]
                        row.updated_at = now
                rows = self._plan_rows(parent, subtasks, number=number, position=last, now=now)
                session.add_all(rows)
                try:
                    await session.commit()
                except IntegrityError:
                    # Another creator took one of the numbers (PostgreSQL); number the plan again.
                    if attempt == _NUMBER_RETRIES - 1:
                        raise
                    continue
                for row in rows:
                    await session.refresh(row)
                return [_to_dict(row) for row in rows]
        raise RuntimeError("unreachable")

    async def revise_plan(self, parent_id: str, *, user_id: str, order: Sequence[Mapping[str, Any]], dropped: Mapping[str, str], history: Callable[[list[dict[str, Any]]], Mapping[str, dict[str, Any]]]) -> list[dict[str, Any]] | None:
        """Change what is still to be done of an item, all or none; finished subtasks stay as they are.

        ``order`` lists every subtask that remains. One with the ``id`` of an open
        subtask keeps that row and gets its ``fields``; one with the ``id`` None is
        added. ``after`` holds the 1-based numbers of the entries it waits for, or
        None for all before it. One marked ``busy`` runs now: it keeps its state and
        what it waited for, also when it has ended by now. ``dropped`` maps the open subtasks to cancel to the
        reason. ``history`` gets the rows in their order, once new ones have their
        numbers, and returns the entries to append by item ID, the parent included.
        Returns the rows, or None when the parent or a kept subtask is gone.
        """
        self._check_plan([entry["fields"] for entry in order])
        for attempt in range(_NUMBER_RETRIES):
            async with self._sf() as session:
                await _begin_immediate_if_sqlite(session)
                parent = await session.get(WorkItemRow, parent_id, with_for_update=True)
                if parent is None or parent.user_id != user_id:
                    return None
                now = datetime.now(UTC)
                number = (await session.execute(select(func.max(WorkItemRow.number)).where(WorkItemRow.user_id == user_id))).scalar() or 0
                siblings = {row.id: row for row in (await session.execute(select(WorkItemRow).where(WorkItemRow.parent_id == parent_id, WorkItemRow.user_id == user_id).with_for_update())).scalars()}
                last = max((row.position for row in siblings.values()), default=0.0)
                kept = [(siblings.get(entry["id"]), entry.get("busy")) for entry in order if entry["id"] is not None]
                if any(row is None or (row.status in ("done", "cancelled") and not busy) for row, busy in kept):
                    return None
                new = iter(self._plan_rows(parent, [entry["fields"] for entry in order if entry["id"] is None], number=number, position=last, now=now))
                rows = [next(new) if entry["id"] is None else siblings[entry["id"]] for entry in order]
                for place, (row, entry) in enumerate(zip(rows, order, strict=True), 1):
                    row.position, row.updated_at = last + place, now
                    if entry.get("busy"):
                        for key, value in entry["fields"].items():
                            setattr(row, key, value)
                        continue
                    row.depends_on = None if entry["after"] is None else [rows[n - 1].id for n in entry["after"]]
                    if entry["id"] is None:
                        session.add(row)
                        continue
                    row.status, row.phase, row.waiting_on, row.blocked_reason = "todo", None, None, None
                    for key, value in entry["fields"].items():
                        setattr(row, key, value)
                for part_id, reason in dropped.items():
                    row = siblings.get(part_id)
                    if row is not None and row.status not in ("done", "cancelled"):
                        row.status, row.phase, row.waiting_on, row.updated_at = "cancelled", None, None, now
                        row.history = [*(row.history or []), {"at": coerce_iso(now), "kind": "replaced", "reason": reason}]
                for item_id, entry in history([_to_dict(row) for row in rows]).items():
                    row = parent if item_id == parent_id else next(row for row in rows if row.id == item_id)
                    row.history = [*(row.history or []), {"at": coerce_iso(now), **entry}]
                parent.updated_at = now
                try:
                    await session.commit()
                except IntegrityError:
                    # Another creator took one of the numbers (PostgreSQL); number the new ones again.
                    if attempt == _NUMBER_RETRIES - 1:
                        raise
                    continue
                for row in rows:
                    await session.refresh(row)
                return [_to_dict(row) for row in rows]
        raise RuntimeError("unreachable")

    async def get(self, item_id: str, *, user_id: str) -> dict[str, Any] | None:
        async with self._sf() as session:
            row = await session.get(WorkItemRow, item_id)
            return _to_dict(row) if row is not None and row.user_id == user_id else None

    async def get_many(self, item_ids: Collection[str], *, user_id: str) -> list[dict[str, Any]]:
        """The items with these IDs that still exist, in no particular order."""
        if not item_ids:
            return []
        async with self._sf() as session:
            return [_to_dict(row) for row in (await session.execute(select(WorkItemRow).where(WorkItemRow.id.in_(item_ids), WorkItemRow.user_id == user_id))).scalars()]

    async def list(self, *, user_id: str, project_id: str | None = None, parent_id: str | None = None, source_thread_id: str | None = None, top_level: bool = False, statuses: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
        stmt = select(WorkItemRow).where(WorkItemRow.user_id == user_id)
        if project_id is not None:
            stmt = stmt.where(WorkItemRow.project_id == project_id)
        if parent_id is not None:
            stmt = stmt.where(WorkItemRow.parent_id == parent_id)
        if source_thread_id is not None:
            stmt = stmt.where(WorkItemRow.source_thread_id == source_thread_id)
        if top_level:
            stmt = stmt.where(WorkItemRow.parent_id.is_(None))
        if statuses:
            stmt = stmt.where(WorkItemRow.status.in_(statuses))
        stmt = stmt.order_by(WorkItemRow.position.asc(), WorkItemRow.number.asc())
        async with self._sf() as session:
            return [_to_dict(row) for row in (await session.execute(stmt)).scalars()]

    async def list_running(self) -> list[dict[str, Any]]:
        """Items of every owner that a board step was driving (the startup sweep)."""
        stmt = select(WorkItemRow).where(WorkItemRow.status.in_(("in_progress", "in_review")), WorkItemRow.phase.is_not(None))
        async with self._sf() as session:
            return [_to_dict(row) for row in (await session.execute(stmt)).scalars()]

    async def update(self, item_id: str, *, user_id: str, expected_status: str | None = None, **fields: Any) -> dict[str, Any] | None:
        """Change fields; with ``expected_status`` the change applies only from that column.

        Returns None for a missing or foreign item. Raises ``ValueError`` when
        ``expected_status`` no longer holds, so two writers cannot both move a card.
        """
        unknown = set(fields) - _ITEM_FIELDS
        if unknown:
            raise ValueError(f"Unknown work item fields: {sorted(unknown)}")
        async with self._sf() as session:
            await _begin_immediate_if_sqlite(session)
            row = await session.get(WorkItemRow, item_id, with_for_update=True)
            if row is None or row.user_id != user_id:
                return None
            if expected_status is not None and row.status != expected_status:
                raise ValueError(f"Work item is {row.status}, not {expected_status}")
            for key, value in fields.items():
                setattr(row, key, value)
            row.updated_at = datetime.now(UTC)
            await session.commit()
            await session.refresh(row)
            return _to_dict(row)

    async def append_history(self, item_id: str, *, user_id: str, entry: dict[str, Any], expected_waiting: str | None = None, **fields: Any) -> dict[str, Any] | None:
        """Add a history entry and change fields together.

        With ``expected_waiting`` it raises ``ValueError`` unless the item still
        waits for that, so that two decisions of the owner cannot both count.
        """
        async with self._sf() as session:
            await _begin_immediate_if_sqlite(session)
            row = await session.get(WorkItemRow, item_id, with_for_update=True)
            if row is None or row.user_id != user_id:
                return None
            if expected_waiting is not None and (row.status, row.waiting_on) != ("blocked", expected_waiting):
                raise ValueError(f"Work item is {row.status}, waiting on {row.waiting_on}")
            row.history = [*(row.history or []), {"at": coerce_iso(datetime.now(UTC)), **entry}]
            for key, value in fields.items():
                if key not in _ITEM_FIELDS:
                    raise ValueError(f"Unknown work item field: {key}")
                setattr(row, key, value)
            row.updated_at = datetime.now(UTC)
            await session.commit()
            await session.refresh(row)
            return _to_dict(row)

    async def delete(self, item_id: str, *, user_id: str) -> bool:
        async with self._sf() as session:
            await _begin_immediate_if_sqlite(session)
            row = await session.get(WorkItemRow, item_id, with_for_update=True)
            if row is None or row.user_id != user_id:
                return False
            children = (await session.execute(select(WorkItemRow).where(WorkItemRow.parent_id == item_id, WorkItemRow.user_id == user_id))).scalars().all()
            for child in children:
                await session.delete(child)
            await session.delete(row)
            await session.commit()
            return True


class AgentTeamRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._sf = session_factory

    async def create(self, *, user_id: str, name: str, lead_agent: str, description: str = "", reviewer_agent: str | None = None, members: list[dict[str, str]] | None = None) -> dict[str, Any]:
        now = datetime.now(UTC)
        row = AgentTeamRow(id=uuid.uuid4().hex, user_id=user_id, name=name, description=description, lead_agent=lead_agent, reviewer_agent=reviewer_agent, members=list(members or []), created_at=now, updated_at=now)
        async with self._sf() as session:
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return _to_dict(row)

    async def get(self, team_id: str, *, user_id: str) -> dict[str, Any] | None:
        async with self._sf() as session:
            row = await session.get(AgentTeamRow, team_id)
            return _to_dict(row) if row is not None and row.user_id == user_id else None

    async def list(self, *, user_id: str) -> list[dict[str, Any]]:
        stmt = select(AgentTeamRow).where(AgentTeamRow.user_id == user_id).order_by(AgentTeamRow.created_at.asc(), AgentTeamRow.id.asc())
        async with self._sf() as session:
            return [_to_dict(row) for row in (await session.execute(stmt)).scalars()]

    async def update(self, team_id: str, *, user_id: str, **fields: Any) -> dict[str, Any] | None:
        unknown = set(fields) - _TEAM_FIELDS
        if unknown:
            raise ValueError(f"Unknown team fields: {sorted(unknown)}")
        async with self._sf() as session:
            row = await session.get(AgentTeamRow, team_id)
            if row is None or row.user_id != user_id:
                return None
            for key, value in fields.items():
                setattr(row, key, value)
            row.updated_at = datetime.now(UTC)
            await session.commit()
            await session.refresh(row)
            return _to_dict(row)

    async def remove_member(self, agent: str, *, user_id: str) -> None:
        """Take ``agent`` out of the members of every team of the owner."""
        async with self._sf() as session:
            await _begin_immediate_if_sqlite(session)
            rows = (await session.execute(select(AgentTeamRow).where(AgentTeamRow.user_id == user_id).with_for_update())).scalars()
            for row in rows:
                left = [m for m in row.members or [] if m.get("agent") != agent]
                if len(left) != len(row.members or []):
                    row.members = left
                    row.updated_at = datetime.now(UTC)
            await session.commit()

    async def delete(self, team_id: str, *, user_id: str) -> bool:
        async with self._sf() as session:
            row = await session.get(AgentTeamRow, team_id)
            if row is None or row.user_id != user_id:
                return False
            await session.delete(row)
            await session.commit()
            return True
