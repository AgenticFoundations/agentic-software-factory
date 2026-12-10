from contextlib import suppress
from uuid import UUID

import structlog
from psycopg.errors import UniqueViolation
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from asf_control_plane.errors import ControlPlaneError
from asf_control_plane.pagination import paginate
from asf_control_plane.projects.entities import ProjectRecord
from asf_control_plane.projects.errors import (
    ProjectDeletedError,
    ProjectNotActiveError,
    ProjectNotFoundError,
    ProjectNotStoppedError,
    SlugTakenError,
)
from asf_control_plane.projects.schemas import ProjectCreate, ProjectStatus, ProjectUpdate
from asf_control_plane.resources.interface import ProjectRef, Resources, ResourcesConflictError

log = structlog.stdlib.get_logger(__name__)

SLUG_CONSTRAINT = "uq_projects_slug"


class HarnessSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASF_HARNESS_")

    version: str = Field(default="0.1.0", pattern=r"^\d+\.\d+\.\d+$", max_length=40)


def project_ref(project: ProjectRecord) -> ProjectRef:
    return ProjectRef(id=project.id, slug=project.slug)


def best_effort_remove(resources: Resources, project: ProjectRecord) -> None:
    # Best effort: the original error matters more than a failed cleanup.
    with suppress(ControlPlaneError):
        resources.remove(project_ref(project))


def create_project(
    session: Session, new_project: ProjectCreate, resources: Resources
) -> ProjectRecord:
    project = ProjectRecord(
        **new_project.model_dump(),
        harness_version=HarnessSettings.model_validate({}).version,
    )
    session.add(project)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        orig = exc.orig
        if isinstance(orig, UniqueViolation) and orig.diag.constraint_name == SLUG_CONSTRAINT:
            raise SlugTakenError from exc
        raise
    # Flushed, not committed: a failed create leaves no row and no resources (they may exist
    # even if ensure failed).
    try:
        resources.ensure(project_ref(project))
    except ResourcesConflictError as exc:
        raise SlugTakenError from exc
    except ControlPlaneError:
        best_effort_remove(resources, project)
        raise
    try:
        session.commit()
    except Exception as exc:
        log.warning("project_save_failed", log_id="3af0dd", error_type=type(exc).__name__)
        best_effort_remove(resources, project)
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


def get_project_for_update(session: Session, project_id: UUID) -> ProjectRecord:
    # Concurrent changes to one project run one after the other.
    project = session.get(ProjectRecord, project_id, with_for_update=True)
    if project is None:
        raise ProjectNotFoundError
    return project


def update_project(session: Session, project_id: UUID, changes: ProjectUpdate) -> ProjectRecord:
    project = get_project_for_update(session, project_id)
    if project.status == "deleted":
        raise ProjectDeletedError
    for field, value in changes.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(project, field, value)
    session.commit()
    session.refresh(project)
    log.info("project_updated", log_id="966900", project_id=str(project.id))
    return project


def save_status(session: Session, project: ProjectRecord, status: ProjectStatus) -> ProjectRecord:
    project.status = status
    session.commit()
    session.refresh(project)
    log.info("project_status_changed", log_id="ed5853", project_id=str(project.id), status=status)
    return project


def stop_project(session: Session, project_id: UUID) -> ProjectRecord:
    project = get_project_for_update(session, project_id)
    if project.status != "active":
        raise ProjectNotActiveError
    return save_status(session, project, "stopped")


def start_project(session: Session, project_id: UUID) -> ProjectRecord:
    project = get_project_for_update(session, project_id)
    if project.status != "stopped":
        raise ProjectNotStoppedError
    return save_status(session, project, "active")


def delete_project(session: Session, project_id: UUID, resources: Resources) -> ProjectRecord:
    project = get_project_for_update(session, project_id)
    if project.status == "deleted":
        raise ProjectDeletedError
    # Resources first: if removing them fails, the project stays as it was and a retry is safe.
    resources.remove(project_ref(project))
    return save_status(session, project, "deleted")
