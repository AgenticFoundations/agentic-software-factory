from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from asf_control_plane.db import Base


class ProjectRecord(Base):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'stopped', 'deleted')", name="status"),
        CheckConstraint("max_sandboxes BETWEEN 1 AND 10", name="max_sandboxes"),
        CheckConstraint("sync_state IN ('pending', 'synced', 'failed')", name="sync_state"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="active")
    max_sandboxes: Mapped[int]
    harness_version: Mapped[str] = mapped_column(String(40))
    # Whether the project's resources match its status; the reconciler brings them in line.
    sync_state: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    sync_error: Mapped[str | None] = mapped_column(Text)
    # Failed attempts in a row; sets how long the reconciler waits before the next one.
    sync_attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When the reconciler looks at the project next; NULL once nothing is left to do.
    next_sync_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
