"""Let a work item wait for its owner's acceptance and name the model of its agents."""

import sqlalchemy as sa

from vassilflow.persistence.migrations._helpers import safe_add_column, safe_drop_column

revision = "0072_work_item_acceptance"
down_revision = "0071_project_data_policy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    safe_add_column("work_items", sa.Column("acceptance", sa.Boolean(), nullable=True))
    safe_add_column("work_items", sa.Column("model_name", sa.String(length=128), nullable=True))


def downgrade() -> None:
    safe_drop_column("work_items", "model_name")
    safe_drop_column("work_items", "acceptance")
