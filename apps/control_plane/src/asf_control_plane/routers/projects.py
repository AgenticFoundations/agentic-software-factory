"""Projects: create, read, update, stop, start, delete (soft), restore; their sandboxes."""

from fastapi import APIRouter, status

from asf_control_plane.routers.params import PageParams, ProjectIdPath
from asf_control_plane.routers.responses import errors
from asf_control_plane.routers.stubs import NOT_IMPLEMENTED, not_implemented
from asf_control_plane.schemas.projects import Project, ProjectCreate, ProjectList, ProjectUpdate
from asf_control_plane.schemas.sandboxes import SandboxList

router = APIRouter(prefix="/projects", tags=["projects"])

LOCATION = {"Location": {"description": "URL of the new project.", "schema": {"type": "string"}}}
NOT_FOUND = "Project not found."


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create a project",
    description=(
        "Creates the project and provisions its namespace `asf-<slug>` (restricted pods, "
        "no network by default, quota of `max_sandboxes`) and its runtime. Sandboxes are "
        "created later, on demand. Agents listed in `agents` are added right away."
    ),
    responses={
        201: {"description": "Project created.", "headers": LOCATION},
        **errors(
            {
                404: "A key in `agents` matches no agent definition.",
                409: "The slug is already taken.",
            }
        ),
        **NOT_IMPLEMENTED,
    },
)
def create_project(body: ProjectCreate) -> Project:
    not_implemented()


@router.get(
    "",
    summary="List projects",
    description="Lists projects that are active or stopped.",
    responses={200: {"description": "The projects."}, **NOT_IMPLEMENTED},
)
def list_projects(page: PageParams) -> ProjectList:
    not_implemented()


@router.get(
    "/{project_id}",
    summary="Get a project",
    description="Returns one project, including its status.",
    responses={200: {"description": "The project."}, **errors({404: NOT_FOUND}), **NOT_IMPLEMENTED},
)
def get_project(project_id: ProjectIdPath) -> Project:
    not_implemented()


@router.patch(
    "/{project_id}",
    summary="Update a project",
    description=(
        "Changes name, description or `max_sandboxes`. Lowering `max_sandboxes` removes the "
        "extra sandboxes and moves their agents to the remaining ones."
    ),
    responses={
        200: {"description": "The updated project."},
        **errors({404: NOT_FOUND, 409: "The project is deleted."}),
        **NOT_IMPLEMENTED,
    },
)
def update_project(project_id: ProjectIdPath, body: ProjectUpdate) -> Project:
    not_implemented()


@router.post(
    "/{project_id}/stop",
    summary="Stop development",
    description=(
        "Halts the agents and removes the sandboxes. The runtime keeps running, so chat "
        "history stays readable. Files and config are kept."
    ),
    responses={
        200: {"description": "Project stopped."},
        **errors({404: NOT_FOUND, 409: "The project is not active."}),
        **NOT_IMPLEMENTED,
    },
)
def stop_project(project_id: ProjectIdPath) -> Project:
    not_implemented()


@router.post(
    "/{project_id}/start",
    summary="Resume development",
    description=(
        "Recreates sandboxes for the project's agents, up to `max_sandboxes`, and lets the "
        "agents work again."
    ),
    responses={
        200: {"description": "Project active."},
        **errors({404: NOT_FOUND, 409: "The project is not stopped."}),
        **NOT_IMPLEMENTED,
    },
)
def start_project(project_id: ProjectIdPath) -> Project:
    not_implemented()


@router.delete(
    "/{project_id}",
    summary="Delete a project",
    description=(
        "Soft delete: pushes the latest work to GitHub, then removes the namespace and "
        "everything in it, conversations included. The project's config is kept with "
        "status `deleted`."
    ),
    responses={
        200: {"description": "Project deleted."},
        **errors({404: NOT_FOUND, 409: "The project is already deleted."}),
        **NOT_IMPLEMENTED,
    },
)
def delete_project(project_id: ProjectIdPath) -> Project:
    not_implemented()


@router.post(
    "/{project_id}/restore",
    summary="Restore a deleted project",
    description=(
        "Provisions the project again from its saved config and clones its source code from "
        "GitHub. Conversations are not restored."
    ),
    responses={
        200: {"description": "Project restored."},
        **errors(
            {
                404: NOT_FOUND,
                409: "The project is not deleted, or another project now has its slug.",
            }
        ),
        **NOT_IMPLEMENTED,
    },
)
def restore_project(project_id: ProjectIdPath) -> Project:
    not_implemented()


@router.get(
    "/{project_id}/sandboxes",
    summary="List a project's sandboxes",
    description="The project's sandboxes, live from Kubernetes, with the agents in each.",
    responses={
        200: {"description": "The project's sandboxes."},
        **errors({404: NOT_FOUND}),
        **NOT_IMPLEMENTED,
    },
)
def list_project_sandboxes(project_id: ProjectIdPath, page: PageParams) -> SandboxList:
    not_implemented()
