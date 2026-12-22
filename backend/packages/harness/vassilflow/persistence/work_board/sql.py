"""SQL repositories for the work board.

Every method takes the owner explicitly: the board service also runs outside a
request (background steps, the startup sweep), where no user context is bound.
A foreign row is indistinguishable from a missing one.
"""

from __future__ import annotations

import uuid
from collections.abc import Collection, Mapping, Sequence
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

    async def create(self, *, user_id: str, title: str, **fields: Any) -> dict[str, Any]:
        unknown = set(fields) - _ITEM_FIELDS - {"parent_id"}
        if unknown:
            raise ValueError(f"Unknown work item fields: {sorted(unknown)}")
        for attempt in range(_NUMBER_RETRIES):
            async with self._sf() as session:
                await _begin_immediate_if_sqlite(session)
                number = (await session.execute(select(func.max(WorkItemRow.number)).where(WorkItemRow.user_id == user_id))).scalar() or 0
                now = datetime.now(UTC)
                row = WorkItemRow(
                    id=uuid.uuid4().hex,
                    user_id=user_id,
                    number=number + 1,
                    title=title,
                    description=fields.pop("description", "") or "",
                    status=fields.pop("status", "backlog"),
                    priority=fields.pop("priority", "medium"),
                    position=fields.pop("position", float(number + 1)),
                    review_round=fields.pop("review_round", 0),
                    history=fields.pop("history", []),
                    created_at=now,
                    updated_at=now,
                    **fields,
                )
                session.add(row)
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

    async def write_plan(self, parent_id: str, *, user_id: str, subtasks: Sequence[Mapping[str, Any]], replaces: Collection[str] = ()) -> list[dict[str, Any]] | None:
        """Add ``subtasks`` after the parent's existing ones, all or none.

        The open subtasks in ``replaces`` are cancelled in the same transaction.
        A stop or a crash therefore never leaves half a plan, which a later
        start would run to the end and report as done. ``after`` in a subtask
        holds the 1-based numbers of the entries in this plan it waits for; it
        is stored as their IDs in ``depends_on``. Returns the new subtasks, or
        None when the parent is missing or foreign.
        """
        after = [fields.get("after") for fields in subtasks]
        subtasks = [{key: value for key, value in fields.items() if key != "after"} for fields in subtasks]
        for fields in subtasks:
            unknown = set(fields) - _ITEM_FIELDS
            if unknown:
                raise ValueError(f"Unknown work item fields: {sorted(unknown)}")
        for attempt in range(_NUMBER_RETRIES):
            async with self._sf() as session:
                await _begin_immediate_if_sqlite(session)
                parent = await session.get(WorkItemRow, parent_id, with_for_update=True)
                if parent is None or parent.user_id != user_id:
                    return None
                now = datetime.now(UTC)
                number = (await session.execute(select(func.max(WorkItemRow.number)).where(WorkItemRow.user_id == user_id))).scalar() or 0
                siblings = (await session.execute(select(WorkItemRow).where(WorkItemRow.parent_id == parent_id, WorkItemRow.user_id == user_id))).scalars().all()
                last = max((row.position for row in siblings), default=0.0)
                for row in siblings:
                    if row.id in replaces and row.status not in ("done", "cancelled"):
                        row.status, row.phase, row.waiting_on = "cancelled", None, None
                        row.history = [*(row.history or []), {"at": coerce_iso(now), "kind": "replaced"}]
                        row.updated_at = now
                ids = [uuid.uuid4().hex for _ in subtasks]
                rows = [
                    WorkItemRow(
                        id=ids[index - 1],
                        user_id=user_id,
                        number=number + index,
                        parent_id=parent_id,
                        position=last + index,
                        created_at=now,
                        updated_at=now,
                        depends_on=None if after[index - 1] is None else [ids[n - 1] for n in after[index - 1]],
                        **{"project_id": parent.project_id, "priority": parent.priority, "status": "todo", "history": [], **fields},
                    )
                    for index, fields in enumerate(subtasks, 1)
                ]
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

    async def get(self, item_id: str, *, user_id: str) -> dict[str, Any] | None:
        async with self._sf() as session:
            row = await session.get(WorkItemRow, item_id)
            return _to_dict(row) if row is not None and row.user_id == user_id else None

    async def list(self, *, user_id: str, project_id: str | None = None, parent_id: str | None = None, top_level: bool = False, statuses: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
        stmt = select(WorkItemRow).where(WorkItemRow.user_id == user_id)
        if project_id is not None:
            stmt = stmt.where(WorkItemRow.project_id == project_id)
        if parent_id is not None:
            stmt = stmt.where(WorkItemRow.parent_id == parent_id)
        elif top_level:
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

    async def append_history(self, item_id: str, *, user_id: str, entry: dict[str, Any], **fields: Any) -> dict[str, Any] | None:
        async with self._sf() as session:
            await _begin_immediate_if_sqlite(session)
            row = await session.get(WorkItemRow, item_id, with_for_update=True)
            if row is None or row.user_id != user_id:
                return None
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

    async def delete(self, team_id: str, *, user_id: str) -> bool:
        async with self._sf() as session:
            row = await session.get(AgentTeamRow, team_id)
            if row is None or row.user_id != user_id:
                return False
            await session.delete(row)
            await session.commit()
            return True
