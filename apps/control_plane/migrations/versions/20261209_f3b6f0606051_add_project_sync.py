"""add project states and background sync.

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
    op.add_column(
        "projects",
        sa.Column("sync_attempts", sa.Integer(), server_default="0", nullable=False),
    )
    # Due now, so the reconciler checks every existing project once.
    op.add_column(
        "projects",
        sa.Column(
            "next_sync_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
    )
    op.create_index(op.f("ix_projects_next_sync_at"), "projects", ["next_sync_at"])


def downgrade() -> None:
    op.drop_index(op.f("ix_projects_next_sync_at"), table_name="projects")
    op.drop_column("projects", "next_sync_at")
    op.drop_column("projects", "sync_attempts")
    op.drop_column("projects", "state_reason")
    op.drop_constraint(op.f("ck_projects_state"), "projects", type_="check")
    # Each -ing state becomes the state it was heading to.
    op.execute(
        "UPDATE projects SET state = CASE state WHEN 'stopping' THEN 'stopped' "
        "WHEN 'deleting' THEN 'deleted' WHEN 'creating' THEN 'active' "
        "WHEN 'starting' THEN 'active' ELSE state END"
    )
    op.alter_column("projects", "state", new_column_name="status")
    op.create_check_constraint(
        op.f("ck_projects_status"), "projects", "status IN ('active', 'stopped', 'deleted')"
    )
