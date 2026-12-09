from fastapi import APIRouter, Request, Response, status

from asf_control_plane.dependencies import SessionDep
from asf_control_plane.pagination import InvalidCursorError
from asf_control_plane.params import PageParams, ProjectIdPath
from asf_control_plane.projects import service
from asf_control_plane.projects.entities import ProjectRecord
from asf_control_plane.projects.errors import (
    ClusterRejectedError,
    ClusterUnavailableError,
    ProjectDeletedError,
    ProjectNotActiveError,
    ProjectNotFoundError,
    ProjectNotStoppedError,
    SlugTakenError,
)
from asf_control_plane.projects.namespaces import ProjectNamespacesDep
from asf_control_plane.projects.schemas import Project, ProjectCreate, ProjectList, ProjectUpdate
from asf_control_plane.responses import (
    NOT_IMPLEMENTED_RESPONSES,
    created_response,
    error_responses,
)
from asf_control_plane.sandboxes.schemas import SandboxList

router = APIRouter(prefix="/projects", tags=["projects"])

CLUSTER_ERROR_RESPONSES = {502: ClusterRejectedError.detail, 503: ClusterUnavailableError.detail}


def to_project(record: ProjectRecord) -> Project:
    return Project.model_validate(record, from_attributes=True)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create a project",
    description=(
        "Creates the project with status `active` and provisions its isolated Kubernetes "
        "namespace before responding. If provisioning fails, the project is not created."
    ),
    responses={
        201: created_response("The new project."),
        **error_responses({409: SlugTakenError.detail, **CLUSTER_ERROR_RESPONSES}),
    },
)
def create_project(
    body: ProjectCreate,
    session: SessionDep,
    namespaces: ProjectNamespacesDep,
    request: Request,
    response: Response,
) -> Project:
    record = service.create_project(session, body, namespaces)
    response.headers["Location"] = request.app.url_path_for("get_project", project_id=record.id)
    return to_project(record)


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
    records, next_cursor = service.list_projects(session, page.limit, page.cursor)
    return ProjectList(items=[to_project(r) for r in records], next_cursor=next_cursor)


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
    return to_project(service.get_project(session, project_id))


@router.patch(
    "/{project_id}",
    summary="Update a project",
    description="Changes name, description or `max_sandboxes`. A deleted project can't be changed.",
    responses={
        200: {"description": "The updated project."},
        **error_responses({404: ProjectNotFoundError.detail, 409: ProjectDeletedError.detail}),
    },
)
def update_project(project_id: ProjectIdPath, body: ProjectUpdate, session: SessionDep) -> Project:
    return to_project(service.update_project(session, project_id, body))


@router.post(
    "/{project_id}/stop",
    summary="Stop development",
    description="Marks the project `stopped`; its namespace and config are kept.",
    responses={
        200: {"description": "The project, now `stopped`."},
        **error_responses({404: ProjectNotFoundError.detail, 409: ProjectNotActiveError.detail}),
    },
)
def stop_project(project_id: ProjectIdPath, session: SessionDep) -> Project:
    return to_project(service.stop_project(session, project_id))


@router.post(
    "/{project_id}/start",
    summary="Resume development",
    description="Marks a `stopped` project `active` again.",
    responses={
        200: {"description": "The project, now `active`."},
        **error_responses({404: ProjectNotFoundError.detail, 409: ProjectNotStoppedError.detail}),
    },
)
def start_project(project_id: ProjectIdPath, session: SessionDep) -> Project:
    return to_project(service.start_project(session, project_id))


@router.delete(
    "/{project_id}",
    summary="Delete a project",
    description=(
        "Soft delete: removes the project's namespace and everything in it; removal may still be "
        "finishing when the response arrives. Config is kept (status `deleted`) and the slug "
        "stays taken. Safe to retry if the cluster fails."
    ),
    responses={
        200: {"description": "The project, now `deleted`."},
        **error_responses(
            {
                404: ProjectNotFoundError.detail,
                409: ProjectDeletedError.detail,
                **CLUSTER_ERROR_RESPONSES,
            }
        ),
    },
)
def delete_project(
    project_id: ProjectIdPath, session: SessionDep, namespaces: ProjectNamespacesDep
) -> Project:
    return to_project(service.delete_project(session, project_id, namespaces))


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
                409: "The project is not deleted.",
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
