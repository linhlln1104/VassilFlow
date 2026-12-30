"""Let a project's owner switch on running its code, in an environment of the operator."""

import sqlalchemy as sa

from vassilflow.persistence.migrations._helpers import safe_add_column, safe_drop_column

revision = "0073_project_checks"
down_revision = "0072_work_item_acceptance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    safe_add_column("projects", sa.Column("checks", sa.JSON(), nullable=True))


def downgrade() -> None:
    safe_drop_column("projects", "checks")
