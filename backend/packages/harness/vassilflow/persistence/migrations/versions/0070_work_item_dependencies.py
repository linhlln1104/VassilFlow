"""Record which subtasks a work board subtask waits for."""

import sqlalchemy as sa

from vassilflow.persistence.migrations._helpers import safe_add_column, safe_drop_column

revision = "0070_work_item_dependencies"
down_revision = "0069_work_board"
branch_labels = None
depends_on = None


def upgrade() -> None:
    safe_add_column("work_items", sa.Column("depends_on", sa.JSON(), nullable=True))


def downgrade() -> None:
    safe_drop_column("work_items", "depends_on")
