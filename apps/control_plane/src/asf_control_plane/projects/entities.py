from datetime import datetime
from typing import get_args
from uuid import UUID, uuid4

from asf_contracts.project import DEFAULT_DRAFT_TIMEOUT_MINUTES
from sqlalchemy import CheckConstraint, DateTime, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from asf_control_plane.common import (
    MAX_DRAFT_TIMEOUT_MINUTES,
    MAX_SANDBOXES,
    MIN_DRAFT_TIMEOUT_MINUTES,
    MIN_SANDBOXES,
    ProjectState,
)
from asf_control_plane.db import Base


class ProjectRecord(Base):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint(
            f"state IN ({', '.join(f"'{state}'" for state in get_args(ProjectState))})",
            name="state",
        ),
        CheckConstraint(
            f"max_sandboxes BETWEEN {MIN_SANDBOXES} AND {MAX_SANDBOXES}", name="max_sandboxes"
        ),
        CheckConstraint(
            "requirements_draft_timeout_minutes BETWEEN "
            f"{MIN_DRAFT_TIMEOUT_MINUTES} AND {MAX_DRAFT_TIMEOUT_MINUTES}",
            name="requirements_draft_timeout_minutes",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)
    # An -ing state names where the project is heading (creating and starting → active); the
    # reconciler moves it there.
    state: Mapped[ProjectState] = mapped_column(String(20), default="creating")
    state_reason: Mapped[str | None] = mapped_column(Text)
    max_sandboxes: Mapped[int]
    # A control plane one release behind, still serving during a rollout, inserts projects
    # without it.
    requirements_draft_timeout_minutes: Mapped[int] = mapped_column(
        server_default=text(str(DEFAULT_DRAFT_TIMEOUT_MINUTES))
    )
    harness_version: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Changed only by the user's requests, never by the reconciler.
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
