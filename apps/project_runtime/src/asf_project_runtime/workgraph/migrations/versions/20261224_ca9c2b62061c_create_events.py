"""create events.

Revision ID: ca9c2b62061c
Revises:
Create Date: 2026-12-24 11:42:39.953195
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ca9c2b62061c"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("type", sa.String(length=100), nullable=False),
        sa.Column(
            "status", sa.Enum("queued", "running", "done", native_enum=False), nullable=False
        ),
        sa.Column("emitted_by", sa.String(length=100), nullable=False),
        sa.Column("handler", sa.String(length=100), nullable=True),
        sa.Column("priority", sa.Integer(), nullable=True),
        sa.Column("task", sa.String(length=100), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("not_before", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_events_status", "events", ["status"])
    op.create_index("ix_events_type", "events", ["type"])


def downgrade() -> None:
    op.drop_table("events")
