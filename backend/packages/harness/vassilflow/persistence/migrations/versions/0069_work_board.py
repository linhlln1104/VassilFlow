"""work board: work_items and agent_teams.

Revision ID: 0069_work_board
Revises: 0068_coordination_parent_thread
Create Date: 2026-12-22
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0069_work_board"
down_revision: str | Sequence[str] | None = "0068_coordination_parent_thread"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("work_items"):
        op.create_table(
            "work_items",
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("user_id", sa.String(length=64), nullable=False),
            sa.Column("number", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(length=300), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("project_id", sa.String(length=64), nullable=True),
            sa.Column("parent_id", sa.String(length=64), nullable=True),
            sa.Column("status", sa.String(length=16), nullable=False),
            sa.Column("priority", sa.String(length=16), nullable=False),
            sa.Column("position", sa.Float(), nullable=False),
            sa.Column("assignee_kind", sa.String(length=16), nullable=True),
            sa.Column("assignee", sa.String(length=128), nullable=True),
            sa.Column("reviewer_agent", sa.String(length=128), nullable=True),
            sa.Column("source_thread_id", sa.String(length=64), nullable=True),
            sa.Column("home_thread_id", sa.String(length=64), nullable=True),
            sa.Column("phase", sa.String(length=32), nullable=True),
            sa.Column("waiting_on", sa.String(length=32), nullable=True),
            sa.Column("blocked_reason", sa.Text(), nullable=True),
            sa.Column("active", sa.JSON(), nullable=True),
            sa.Column("review_round", sa.Integer(), nullable=False),
            sa.Column("history", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("user_id", "number", name="uq_work_items_user_number"),
        )
        op.create_index("ix_work_items_user_id", "work_items", ["user_id"])
        op.create_index("ix_work_items_project_id", "work_items", ["project_id"])
        op.create_index("ix_work_items_user_status", "work_items", ["user_id", "status"])
        op.create_index("ix_work_items_parent_id", "work_items", ["parent_id"])
    if not inspector.has_table("agent_teams"):
        op.create_table(
            "agent_teams",
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("user_id", sa.String(length=64), nullable=False),
            sa.Column("name", sa.String(length=128), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("lead_agent", sa.String(length=128), nullable=False),
            sa.Column("reviewer_agent", sa.String(length=128), nullable=True),
            sa.Column("members", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_agent_teams_user_id", "agent_teams", ["user_id"])


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if inspector.has_table("agent_teams"):
        op.drop_index("ix_agent_teams_user_id", table_name="agent_teams")
        op.drop_table("agent_teams")
    if inspector.has_table("work_items"):
        for name in ("ix_work_items_parent_id", "ix_work_items_user_status", "ix_work_items_project_id", "ix_work_items_user_id"):
            op.drop_index(name, table_name="work_items")
        op.drop_table("work_items")
