from uuid import UUID

import structlog
from psycopg.errors import UniqueViolation
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from asf_control_plane.pagination import paginate
from asf_control_plane.projects.entities import ProjectRecord
from asf_control_plane.projects.errors import (
    ProjectDeletedError,
    ProjectNotActiveError,
    ProjectNotFoundError,
    ProjectNotStoppedError,
    SlugTakenError,
)
from asf_control_plane.projects.schemas import ProjectCreate, ProjectState, ProjectUpdate

log = structlog.stdlib.get_logger(__name__)

SLUG_CONSTRAINT = "uq_projects_slug"
GONE = ("deleting", "deleted")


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
        .where(ProjectRecord.state.not_in(GONE))
        .order_by(ProjectRecord.created_at.desc(), ProjectRecord.id.desc())
    )
    return paginate(session, query, limit, cursor)


def get_project(session: Session, project_id: UUID) -> ProjectRecord:
    project = session.get(ProjectRecord, project_id)
    if project is None:
        raise ProjectNotFoundError
    return project


def get_project_for_update(session: Session, project_id: UUID) -> ProjectRecord:
    # Concurrent changes to one project run one after the other.
    project = session.get(ProjectRecord, project_id, with_for_update=True)
    if project is None:
        raise ProjectNotFoundError
    return project


def update_project(session: Session, project_id: UUID, changes: ProjectUpdate) -> ProjectRecord:
    project = get_project_for_update(session, project_id)
    if project.state in GONE:
        raise ProjectDeletedError
    for field, value in changes.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(project, field, value)
    project.updated_at = func.now()
    session.commit()
    session.refresh(project)
    log.info("project_updated", log_id="966900", project_id=str(project.id))
    return project


def move_to(session: Session, project: ProjectRecord, state: ProjectState) -> ProjectRecord:
    project.state = state
    project.state_reason = None
    project.sync_attempts = 0
    project.next_sync_at = func.now()
    project.updated_at = func.now()
    session.commit()
    session.refresh(project)
    log.info("project_state_changed", log_id="4906ab", project_id=str(project.id), state=state)
    return project


def stop_project(session: Session, project_id: UUID) -> ProjectRecord:
    project = get_project_for_update(session, project_id)
    if project.state != "active":
        raise ProjectNotActiveError
    return move_to(session, project, "stopping")


def start_project(session: Session, project_id: UUID) -> ProjectRecord:
    project = get_project_for_update(session, project_id)
    if project.state != "stopped":
        raise ProjectNotStoppedError
    return move_to(session, project, "starting")


def delete_project(session: Session, project_id: UUID) -> ProjectRecord:
    project = get_project_for_update(session, project_id)
    if project.state in GONE:
        raise ProjectDeletedError
    return move_to(session, project, "deleting")


def sync_project(session: Session, project_id: UUID) -> ProjectRecord:
    project = get_project_for_update(session, project_id)
    project.next_sync_at = func.now()
    session.commit()
    session.refresh(project)
    log.info("project_sync_requested", log_id="a006e0", project_id=str(project.id))
    return project
