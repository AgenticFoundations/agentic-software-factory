"""add requirements draft timeout.

Revision ID: 10b80f38bbc0
Revises: fa18314600aa
Create Date: 2026-12-24 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "10b80f38bbc0"
down_revision: str | Sequence[str] | None = "fa18314600aa"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "projects",
        sa.Column(
            "requirements_draft_timeout_minutes",
            sa.Integer(),
            server_default=sa.text("60"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("ck_projects_requirements_draft_timeout_minutes"),
        "projects",
        "requirements_draft_timeout_minutes BETWEEN 5 AND 1440",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_projects_requirements_draft_timeout_minutes"), "projects", type_="check"
    )
    op.drop_column("projects", "requirements_draft_timeout_minutes")
