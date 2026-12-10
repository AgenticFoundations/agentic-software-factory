from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from asf_control_plane.db import Base


class ProjectRecord(Base):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint(
            "state IN ('creating', 'active', 'stopping', 'stopped', 'starting', 'deleting', "
            "'deleted')",
            name="state",
        ),
        CheckConstraint("max_sandboxes BETWEEN 1 AND 10", name="max_sandboxes"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)
    # An -ing state names where the project is heading (creating and starting → active); the
    # reconciler moves it there.
    state: Mapped[str] = mapped_column(String(20), default="creating")
    state_reason: Mapped[str | None] = mapped_column(Text)
    max_sandboxes: Mapped[int]
    harness_version: Mapped[str] = mapped_column(String(40))
    # Consecutive failures; reset by success and by every state change a user asks for.
    sync_attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    # NULL once a deleted project's resources are gone: it is not checked again.
    next_sync_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Changed only by the user's requests, never by the reconciler.
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
