"""Let a project restrict its chats to models that run locally."""

import sqlalchemy as sa

from vassilflow.persistence.migrations._helpers import safe_add_column, safe_drop_column

revision = "0071_project_data_policy"
down_revision = "0070_work_item_dependencies"
branch_labels = None
depends_on = None


def upgrade() -> None:
    safe_add_column("projects", sa.Column("data_policy", sa.String(16), nullable=True))


def downgrade() -> None:
    safe_drop_column("projects", "data_policy")
