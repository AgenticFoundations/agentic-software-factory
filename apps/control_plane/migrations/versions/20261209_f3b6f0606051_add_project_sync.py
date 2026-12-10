"""add project sync.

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


def upgrade() -> None:
    # Existing projects start pending, so the reconciler provisions whatever they lack.
    op.add_column(
        "projects",
        sa.Column("sync_state", sa.String(length=20), server_default="pending", nullable=False),
    )
    op.add_column("projects", sa.Column("sync_error", sa.Text(), nullable=True))
    op.add_column(
        "projects",
        sa.Column("sync_attempts", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column("projects", sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True))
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
    op.create_check_constraint(
        op.f("ck_projects_sync_state"), "projects", "sync_state IN ('pending', 'synced', 'failed')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_projects_sync_state"), "projects", type_="check")
    op.drop_index(op.f("ix_projects_next_sync_at"), table_name="projects")
    op.drop_column("projects", "next_sync_at")
    op.drop_column("projects", "synced_at")
    op.drop_column("projects", "sync_attempts")
    op.drop_column("projects", "sync_error")
    op.drop_column("projects", "sync_state")
