from fastapi import APIRouter, status

from asf_control_plane.routers.params import PageParams, ProjectIdPath
from asf_control_plane.routers.responses import (
    NOT_IMPLEMENTED_RESPONSES,
    created_response,
    error_responses,
)
from asf_control_plane.schemas.projects import Project, ProjectCreate, ProjectList, ProjectUpdate
from asf_control_plane.schemas.sandboxes import SandboxList

router = APIRouter(prefix="/projects", tags=["projects"], responses=NOT_IMPLEMENTED_RESPONSES)

PROJECT_NOT_FOUND = "Project not found."


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create a project",
    description=(
        "Provisions the project's Kubernetes namespace (restricted pods, no network by default, "
        "quota of `max_sandboxes`) and runtime. Agents in `agents` are added immediately, each "
        "getting a sandbox up to `max_sandboxes`; without agents, no sandbox runs."
    ),
    responses={
        201: created_response("The new project."),
        **error_responses(
            {
                404: "A key in `agents` matches no agent definition.",
                409: "The slug is already taken.",
            }
        ),
    },
)
def create_project(body: ProjectCreate) -> Project:
    raise NotImplementedError


@router.get(
    "",
    summary="List projects",
    description="Active and stopped projects, newest first; deleted ones are omitted.",
    responses={200: {"description": "A page of projects."}},
)
def list_projects(page: PageParams) -> ProjectList:
    raise NotImplementedError


@router.get(
    "/{project_id}",
    summary="Get a project",
    description="The project and its current status.",
    responses={200: {"description": "The project."}, **error_responses({404: PROJECT_NOT_FOUND})},
)
def get_project(project_id: ProjectIdPath) -> Project:
    raise NotImplementedError


@router.patch(
    "/{project_id}",
    summary="Update a project",
    description=(
        "Changes name, description or `max_sandboxes`. Lowering `max_sandboxes` deletes the "
        "extra sandboxes and moves their agents to the rest; raising it takes effect as agents "
        "are added."
    ),
    responses={
        200: {"description": "The updated project."},
        **error_responses({404: PROJECT_NOT_FOUND, 409: "The project is deleted."}),
    },
)
def update_project(project_id: ProjectIdPath, body: ProjectUpdate) -> Project:
    raise NotImplementedError


@router.post(
    "/{project_id}/stop",
    summary="Stop development",
    description=(
        "Halts the agents and removes the sandboxes. Files, config and the runtime are kept, "
        "so chat history stays readable."
    ),
    responses={
        200: {"description": "The project, now `stopped`."},
        **error_responses({404: PROJECT_NOT_FOUND, 409: "The project is not active."}),
    },
)
def stop_project(project_id: ProjectIdPath) -> Project:
    raise NotImplementedError


@router.post(
    "/{project_id}/start",
    summary="Resume development",
    description=("Recreates sandboxes for the agents, up to `max_sandboxes`, and resumes them."),
    responses={
        200: {"description": "The project, now `active`."},
        **error_responses({404: PROJECT_NOT_FOUND, 409: "The project is not stopped."}),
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
        200: {"description": "The project, now `deleted`."},
        **error_responses({404: PROJECT_NOT_FOUND, 409: "The project is already deleted."}),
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
        200: {"description": "The project, now `active`."},
        **error_responses(
            {
                404: PROJECT_NOT_FOUND,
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
        200: {"description": "A page of sandboxes."},
        **error_responses({404: PROJECT_NOT_FOUND}),
    },
)
def list_project_sandboxes(project_id: ProjectIdPath, page: PageParams) -> SandboxList:
    raise NotImplementedError
