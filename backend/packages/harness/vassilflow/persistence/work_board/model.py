"""ORM models for the work board.

``WorkItemRow``: one unit of work on a user's board. ``number`` is the
per-user display key (``VF-<number>``); ``id`` is the only external identity.
``status`` is the board column. ``assignee_kind`` says who does the work: a
custom agent, a team of agents, or the user. ``home_thread_id`` is the thread
whose files are the item's workspace. ``phase`` and ``active`` describe what
the board service is doing now; ``history`` keeps every attempt and review.
``depends_on`` lists the sibling subtasks a subtask waits for; None means every
earlier one, which is also what rows from before the column mean.

``status`` "blocked" means that the item waits for its owner, and
``waiting_on`` says for what: ``approval`` of work that an agent proposed,
``acceptance`` of the finished result, ``user`` for an answer or a decision,
``subtask`` for the same in a subtask. ``acceptance`` False lets a finished
item count as done at once; None means True. ``model_name`` is the model for
the item's agents that name none of their own.

``AgentTeamRow``: a named group of the user's custom agents. The lead splits
an item into subtasks for the members; the reviewer checks each result.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from vassilflow.persistence.base import Base


def _now() -> datetime:
    return datetime.now(UTC)


class WorkItemRow(Base):
    __tablename__ = "work_items"
    __table_args__ = (
        UniqueConstraint("user_id", "number", name="uq_work_items_user_number"),
        Index("ix_work_items_user_status", "user_id", "status"),
        Index("ix_work_items_parent_id", "parent_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    project_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    parent_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="backlog")
    priority: Mapped[str] = mapped_column(String(16), default="medium")
    position: Mapped[float] = mapped_column(Float, default=0.0)
    assignee_kind: Mapped[str | None] = mapped_column(String(16), nullable=True)
    assignee: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewer_agent: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_thread_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    home_thread_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    phase: Mapped[str | None] = mapped_column(String(32), nullable=True)
    waiting_on: Mapped[str | None] = mapped_column(String(32), nullable=True)
    blocked_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    active: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    review_round: Mapped[int] = mapped_column(Integer, default=0)
    history: Mapped[list] = mapped_column(JSON, default=list)
    depends_on: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    acceptance: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class AgentTeamRow(Base):
    __tablename__ = "agent_teams"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    lead_agent: Mapped[str] = mapped_column(String(128))
    reviewer_agent: Mapped[str | None] = mapped_column(String(128), nullable=True)
    members: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
