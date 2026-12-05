"""baseline: empty starting point.

Revision ID: 5a717518dfd6
Revises:
Create Date: 2026-12-05 04:08:49.659867
"""

from collections.abc import Sequence

revision: str = "5a717518dfd6"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
