from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from asf_control_plane.dependencies import get_session
from asf_control_plane.pagination import InvalidCursorError
from asf_control_plane.params import PageParams, ProjectIdPath
from asf_control_plane.projects import service
from asf_control_plane.projects.entities import ProjectRecord
from asf_control_plane.projects.errors import (
    ProjectNotFoundError,
    SlugTakenError,
    UnknownAgentError,
)
from asf_control_plane.projects.schemas import Project, ProjectCreate, ProjectList, ProjectUpdate
from asf_control_plane.responses import (
    NOT_IMPLEMENTED_RESPONSES,
    created_response,
    error_responses,
)
from asf_control_plane.sandboxes.schemas import SandboxList

router = APIRouter(prefix="/projects", tags=["projects"])

SessionDep = Annotated[Session, Depends(get_session)]


def to_schema(project: ProjectRecord) -> Project:
    return Project.model_validate(project, from_attributes=True)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create a project",
    description=(
        "Creates the project with status `active`. No Kubernetes resources are provisioned."
    ),
    responses={
        201: created_response("The new project."),
        **error_responses(
            {
                404: UnknownAgentError.detail,
                409: SlugTakenError.detail,
            }
        ),
    },
)
def create_project(
    body: ProjectCreate, session: SessionDep, request: Request, response: Response
) -> Project:
    project = service.create_project(session, body)
    response.headers["Location"] = str(request.url_for("get_project", project_id=project.id))
    return to_schema(project)


@router.get(
    "",
    summary="List projects",
    description="Active and stopped projects, newest first; deleted ones are omitted.",
    responses={
        200: {"description": "A page of projects."},
        **error_responses({400: InvalidCursorError.detail}),
    },
)
def list_projects(page: PageParams, session: SessionDep) -> ProjectList:
    projects, next_cursor = service.list_projects(session, page.limit, page.cursor)
    return ProjectList(items=[to_schema(p) for p in projects], next_cursor=next_cursor)


@router.get(
    "/{project_id}",
    summary="Get a project",
    description="The project and its current status.",
    responses={
        200: {"description": "The project."},
        **error_responses({404: ProjectNotFoundError.detail}),
    },
)
def get_project(project_id: ProjectIdPath, session: SessionDep) -> Project:
    return to_schema(service.get_project(session, project_id))


@router.patch(
    "/{project_id}",
    summary="Update a project",
    description="Changes name, description or `max_sandboxes`.",
    responses={
        200: {"description": "The updated project."},
        **error_responses({404: ProjectNotFoundError.detail}),
    },
)
def update_project(project_id: ProjectIdPath, body: ProjectUpdate, session: SessionDep) -> Project:
    return to_schema(service.update_project(session, project_id, body))


@router.post(
    "/{project_id}/stop",
    summary="Stop development",
    description=(
        "Halts the agents and removes the sandboxes. Files, config and the runtime are kept, "
        "so chat history stays readable."
    ),
    responses={
        **NOT_IMPLEMENTED_RESPONSES,
        200: {"description": "The project, now `stopped`."},
        **error_responses({404: ProjectNotFoundError.detail, 409: "The project is not active."}),
    },
)
def stop_project(project_id: ProjectIdPath) -> Project:
    raise NotImplementedError


@router.post(
    "/{project_id}/start",
    summary="Resume development",
    description=("Recreates sandboxes for the agents, up to `max_sandboxes`, and resumes them."),
    responses={
        **NOT_IMPLEMENTED_RESPONSES,
        200: {"description": "The project, now `active`."},
        **error_responses({404: ProjectNotFoundError.detail, 409: "The project is not stopped."}),
    },
)
def start_project(project_id: ProjectIdPath) -> Project:
    raise NotImplementedError


@router.delete(
    "/{project_id}",
    summary="Delete a project",
    description=(
        "Soft delete: pushes the latest work to GitHub, then removes the namespace and "
        "everything in it, including conversations. Config is kept (status `deleted`) for "
        "restore."
    ),
    responses={
        **NOT_IMPLEMENTED_RESPONSES,
        200: {"description": "The project, now `deleted`."},
        **error_responses(
            {404: ProjectNotFoundError.detail, 409: "The project is already deleted."}
        ),
    },
)
def delete_project(project_id: ProjectIdPath) -> Project:
    raise NotImplementedError


@router.post(
    "/{project_id}/restore",
    summary="Restore a deleted project",
    description=(
        "Re-provisions the project from its saved config and clones its code from GitHub. "
        "Conversations are not restored."
    ),
    responses={
        **NOT_IMPLEMENTED_RESPONSES,
        200: {"description": "The project, now `active`."},
        **error_responses(
            {
                404: ProjectNotFoundError.detail,
                409: "The project is not deleted, or another project now has its slug.",
            }
        ),
    },
)
def restore_project(project_id: ProjectIdPath) -> Project:
    raise NotImplementedError


@router.get(
    "/{project_id}/sandboxes",
    summary="List a project's sandboxes",
    description="The project's sandboxes, live from Kubernetes, with the agents in each.",
    responses={
        **NOT_IMPLEMENTED_RESPONSES,
        200: {"description": "A page of sandboxes."},
        **error_responses({404: ProjectNotFoundError.detail}),
    },
)
def list_project_sandboxes(project_id: ProjectIdPath, page: PageParams) -> SandboxList:
    raise NotImplementedError
