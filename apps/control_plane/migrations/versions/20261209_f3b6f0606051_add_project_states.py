"""add project lifecycle states.

Revision ID: f3b6f0606051
Revises: b23b3e1ae788
Create Date: 2026-12-09 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f3b6f0606051"
down_revision: str | Sequence[str] | None = "b23b3e1ae788"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


STATES = "('creating', 'active', 'stopping', 'stopped', 'starting', 'deleting', 'deleted')"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_projects_status"), "projects", type_="check")
    op.alter_column("projects", "status", new_column_name="state")
    op.create_check_constraint(op.f("ck_projects_state"), "projects", f"state IN {STATES}")
    op.add_column("projects", sa.Column("state_reason", sa.Text(), nullable=True))


def downgrade() -> None:
    # The older schema has no in-progress states, and guessing one could mark a project deleted
    # while its resources still exist; the running version settles them within seconds.
    # A DO block, so the check also runs when the downgrade is applied as generated SQL.
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM projects "
        "WHERE state NOT IN ('active', 'stopped', 'deleted')) THEN RAISE EXCEPTION "
        "'Projects are still changing state; downgrade once they settle.'; END IF; END $$"
    )
    op.drop_column("projects", "state_reason")
    op.drop_constraint(op.f("ck_projects_state"), "projects", type_="check")
    op.alter_column("projects", "state", new_column_name="status")
    op.create_check_constraint(
        op.f("ck_projects_status"), "projects", "status IN ('active', 'stopped', 'deleted')"
    )
