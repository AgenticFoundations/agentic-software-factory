"""add project agents.

Revision ID: fa18314600aa
Revises: f3b6f0606051
Create Date: 2026-12-11 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "fa18314600aa"
down_revision: str | Sequence[str] | None = "f3b6f0606051"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "project_agents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("agent_key", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_project_agents_project_id_projects"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_project_agents")),
        sa.UniqueConstraint("project_id", "name", name=op.f("uq_project_agents_project_id_name")),
    )


def downgrade() -> None:
    op.drop_table("project_agents")
