from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from asf_control_plane.db import Base

NAME_CONSTRAINT = "uq_project_agents_project_id_name"


class ProjectAgentRecord(Base):
    __tablename__ = "project_agents"
    # Also the index that lists a project's agents by name.
    __table_args__ = (UniqueConstraint("project_id", "name", name=NAME_CONSTRAINT),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id"))
    agent_key: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
