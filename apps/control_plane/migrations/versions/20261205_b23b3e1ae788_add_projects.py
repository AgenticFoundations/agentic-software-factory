"""add projects.

Revision ID: b23b3e1ae788
Revises: 5a717518dfd6
Create Date: 2026-12-05 18:05:20.458357
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b23b3e1ae788"
down_revision: str | Sequence[str] | None = "5a717518dfd6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("max_sandboxes", sa.Integer(), nullable=False),
        sa.Column("harness_version", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('active', 'stopped', 'deleted')", name=op.f("ck_projects_status")
        ),
        sa.CheckConstraint(
            "max_sandboxes BETWEEN 1 AND 10", name=op.f("ck_projects_max_sandboxes")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_projects")),
        sa.UniqueConstraint("slug", name=op.f("uq_projects_slug")),
    )


def downgrade() -> None:
    op.drop_table("projects")
