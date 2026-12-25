from asf_pagination.errors import InvalidCursorError
from asf_pagination.params import PageParams
from fastapi import APIRouter, Request, Response, status
from fastapi.exceptions import RequestValidationError

from asf_control_plane.dependencies import HarnessVersionDep, SandboxStatusReaderDep, SessionDep
from asf_control_plane.errors import (
    SandboxServiceRejectedError,
    SandboxServiceUnavailableError,
)
from asf_control_plane.params import ProjectIdPath
from asf_control_plane.projects import service
from asf_control_plane.projects.entities import ProjectRecord
from asf_control_plane.projects.errors import (
    ProjectDeletedError,
    ProjectNotActiveError,
    ProjectNotDeletedError,
    ProjectNotFoundError,
    ProjectNotStoppedError,
    SlugTakenError,
)
from asf_control_plane.projects.schemas import Project, ProjectCreate, ProjectList, ProjectUpdate
from asf_control_plane.responses import created_response, error_responses
from asf_control_plane.sandboxes import service as sandboxes
from asf_control_plane.sandboxes.schemas import Sandbox, SandboxList

router = APIRouter(prefix="/projects", tags=["projects"])


def to_project(record: ProjectRecord) -> Project:
    return Project.model_validate(record, from_attributes=True)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create a project",
    description=(
        "Creates the project in state `creating` and responds at once; it becomes `active` once "
        "its resources are set up in the background."
    ),
    responses={
        201: created_response("The new project."),
        **error_responses(SlugTakenError, RequestValidationError),
    },
)
def create_project(
    body: ProjectCreate,
    session: SessionDep,
    harness_version: HarnessVersionDep,
    request: Request,
    response: Response,
) -> Project:
    record = service.create_project(session, body, harness_version)
    response.headers["Location"] = request.app.url_path_for("get_project", project_id=record.id)
    return to_project(record)


@router.get(
    "",
    summary="List projects",
    description="Every project except those being deleted or deleted, newest first.",
    responses={
        200: {"description": "A page of projects."},
        **error_responses(InvalidCursorError, RequestValidationError),
    },
)
def list_projects(page: PageParams, session: SessionDep) -> ProjectList:
    records, next_cursor = service.list_projects(session, page.limit, page.cursor)
    return ProjectList(items=[to_project(r) for r in records], next_cursor=next_cursor)


@router.get(
    "/{project_id}",
    summary="Get a project",
    description="The project and its current state.",
    responses={
        200: {"description": "The project."},
        **error_responses(ProjectNotFoundError, RequestValidationError),
    },
)
def get_project(project_id: ProjectIdPath, session: SessionDep) -> Project:
    return to_project(service.get_project(session, project_id))


@router.patch(
    "/{project_id}",
    summary="Update a project",
    description="Changes a project's settings. A deleted project can't be changed.",
    responses={
        200: {"description": "The updated project."},
        **error_responses(ProjectNotFoundError, ProjectDeletedError, RequestValidationError),
    },
)
def update_project(project_id: ProjectIdPath, body: ProjectUpdate, session: SessionDep) -> Project:
    return to_project(service.update_project(session, project_id, body))


@router.post(
    "/{project_id}/stop",
    summary="Stop development",
    description=(
        "Only an `active` project can be stopped. It moves to `stopping` and becomes `stopped` "
        "in the background; its settings and stored data are kept."
    ),
    responses={
        200: {"description": "The project, now `stopping`."},
        **error_responses(ProjectNotFoundError, ProjectNotActiveError, RequestValidationError),
    },
)
def stop_project(project_id: ProjectIdPath, session: SessionDep) -> Project:
    return to_project(service.stop_project(session, project_id))


@router.post(
    "/{project_id}/start",
    summary="Resume development",
    description=(
        "Only a `stopped` project can be started. It moves to `starting` and becomes `active` "
        "in the background."
    ),
    responses={
        200: {"description": "The project, now `starting`."},
        **error_responses(ProjectNotFoundError, ProjectNotStoppedError, RequestValidationError),
    },
)
def start_project(project_id: ProjectIdPath, session: SessionDep) -> Project:
    return to_project(service.start_project(session, project_id))


@router.delete(
    "/{project_id}",
    summary="Delete a project",
    description=(
        "Soft delete, allowed in any state but `deleting` and `deleted`: the project moves to "
        "`deleting` and becomes `deleted` once everything it ran and stored is gone. Its "
        "settings are kept and the slug stays taken."
    ),
    responses={
        200: {"description": "The project, now `deleting`."},
        **error_responses(ProjectNotFoundError, ProjectDeletedError, RequestValidationError),
    },
)
def delete_project(project_id: ProjectIdPath, session: SessionDep) -> Project:
    return to_project(service.delete_project(session, project_id))


@router.post(
    "/{project_id}/restore",
    summary="Restore a deleted project",
    description=(
        "Sets the project up again from its saved settings and clones its code from GitHub. "
        "Conversations are not restored."
    ),
    responses={
        200: {"description": "The project, now `active`."},
        **error_responses(
            ProjectNotFoundError,
            ProjectNotDeletedError,
            RequestValidationError,
            NotImplementedError,
        ),
    },
)
def restore_project(project_id: ProjectIdPath) -> Project:
    raise NotImplementedError


@router.get(
    "/{project_id}/sandboxes",
    summary="List a project's sandboxes",
    description=(
        "The project's sandboxes as they are now: `max_sandboxes` of them while the project is "
        "active, none once it is stopped or deleted. A change usually shows within a minute; a "
        "sandbox that failed is replaced within about five."
    ),
    responses={
        200: {"description": "A page of sandboxes."},
        **error_responses(
            InvalidCursorError,
            ProjectNotFoundError,
            RequestValidationError,
            SandboxServiceRejectedError,
            SandboxServiceUnavailableError,
        ),
    },
)
def list_project_sandboxes(
    project_id: ProjectIdPath,
    page: PageParams,
    session: SessionDep,
    reader: SandboxStatusReaderDep,
) -> SandboxList:
    statuses, next_cursor = sandboxes.list_project_sandboxes(
        session, reader, project_id, page.limit, page.cursor
    )
    items = [Sandbox.model_validate(s, from_attributes=True) for s in statuses]
    return SandboxList(items=items, next_cursor=next_cursor)
