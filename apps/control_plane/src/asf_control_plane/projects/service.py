from uuid import UUID

import structlog
from psycopg.errors import UniqueViolation
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from asf_control_plane.pagination import paginate
from asf_control_plane.projects.entities import ProjectRecord
from asf_control_plane.projects.errors import ProjectNotFoundError, SlugTakenError
from asf_control_plane.projects.schemas import ProjectCreate, ProjectUpdate

log = structlog.stdlib.get_logger(__name__)

SLUG_CONSTRAINT = "uq_projects_slug"


class HarnessSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASF_HARNESS_")

    version: str = Field(default="0.1.0", pattern=r"^\d+\.\d+\.\d+$", max_length=40)


def create_project(session: Session, new_project: ProjectCreate) -> ProjectRecord:
    project = ProjectRecord(
        **new_project.model_dump(),
        harness_version=HarnessSettings.model_validate({}).version,
    )
    session.add(project)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        orig = exc.orig
        if isinstance(orig, UniqueViolation) and orig.diag.constraint_name == SLUG_CONSTRAINT:
            raise SlugTakenError from exc
        raise
    session.refresh(project)
    log.info("project_created", log_id="6da25f", project_id=str(project.id), slug=project.slug)
    return project


def list_projects(
    session: Session, limit: int, cursor: str | None
) -> tuple[list[ProjectRecord], str | None]:
    query = (
        select(ProjectRecord)
        .where(ProjectRecord.status != "deleted")
        .order_by(ProjectRecord.created_at.desc(), ProjectRecord.id.desc())
    )
    return paginate(session, query, limit, cursor)


def get_project(session: Session, project_id: UUID) -> ProjectRecord:
    project = session.get(ProjectRecord, project_id)
    if project is None:
        raise ProjectNotFoundError
    return project


def update_project(session: Session, project_id: UUID, changes: ProjectUpdate) -> ProjectRecord:
    project = get_project(session, project_id)
    for field, value in changes.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(project, field, value)
    session.commit()
    session.refresh(project)
    log.info("project_updated", log_id="966900", project_id=str(project.id))
    return project
