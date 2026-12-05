"""Projects: create, read, update, stop, start, delete (soft), restore; their sandboxes."""

from fastapi import APIRouter, status

from asf_control_plane.routers.pagination import DEFAULT_LIMIT, Cursor, Limit
from asf_control_plane.routers.stubs import ProjectIdPath, errors, not_implemented
from asf_control_plane.schemas.projects import Project, ProjectCreate, ProjectList, ProjectUpdate
from asf_control_plane.schemas.sandboxes import SandboxList

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create a project",
    description=(
        "Creates the project and provisions it: a namespace `asf-<slug>` (restricted pods, "
        "no network by default, quota of `max_sandboxes`), the runtime, and the sandbox pool. "
        "Agents listed in `agents` are added right away."
    ),
    responses={
        201: {
            "description": "Project created.",
            "headers": {
                "Location": {"description": "URL of the new project.", "schema": {"type": "string"}}
            },
        },
        **errors({409: "The slug is already taken."}),
    },
)
def create_project(body: ProjectCreate) -> Project:
    not_implemented()


@router.get(
    "",
    summary="List projects",
    description="Lists projects that are active or stopped.",
    responses={200: {"description": "The projects."}, **errors()},
)
def list_projects(limit: Limit = DEFAULT_LIMIT, cursor: Cursor = None) -> ProjectList:
    not_implemented()


@router.get(
    "/{project_id}",
    summary="Get a project",
    description="Returns one project, including its status.",
    responses={200: {"description": "The project."}, **errors({404: "Project not found."})},
)
def get_project(project_id: ProjectIdPath) -> Project:
    not_implemented()


@router.patch(
    "/{project_id}",
    summary="Update a project",
    description=(
        "Changes name, description or `max_sandboxes`. A new sandbox limit resizes the pool "
        "and reassigns agents round-robin."
    ),
    responses={
        200: {"description": "The updated project."},
        **errors({404: "Project not found.", 409: "The project is deleted."}),
    },
)
def update_project(project_id: ProjectIdPath, body: ProjectUpdate) -> Project:
    not_implemented()


@router.post(
    "/{project_id}/stop",
    summary="Stop development",
    description=(
        "Removes the sandboxes and halts the agents. The runtime keeps running, so chat "
        "history stays readable. Files and config are kept."
    ),
    responses={
        200: {"description": "Project stopped."},
        **errors({404: "Project not found.", 409: "The project is not active."}),
    },
)
def stop_project(project_id: ProjectIdPath) -> Project:
    not_implemented()


@router.post(
    "/{project_id}/start",
    summary="Resume development",
    description="Recreates the sandbox pool and lets the agents work again.",
    responses={
        200: {"description": "Project active."},
        **errors({404: "Project not found.", 409: "The project is not stopped."}),
    },
)
def start_project(project_id: ProjectIdPath) -> Project:
    not_implemented()


@router.delete(
    "/{project_id}",
    summary="Delete a project",
    description=(
        "Soft delete: pushes the latest work to GitHub, removes the namespace and everything "
        "in it, and keeps the project's config with status `deleted`. Restorable."
    ),
    responses={
        200: {"description": "Project deleted."},
        **errors({404: "Project not found.", 409: "The project is already deleted."}),
    },
)
def delete_project(project_id: ProjectIdPath) -> Project:
    not_implemented()


@router.post(
    "/{project_id}/restore",
    summary="Restore a deleted project",
    description=(
        "Provisions the project again from its saved config and clones its source code from "
        "GitHub. Conversations are restored only if the project's store still exists."
    ),
    responses={
        200: {"description": "Project restored."},
        **errors(
            {
                404: "Project not found.",
                409: "The project is not deleted, or another project now has its slug.",
            }
        ),
    },
)
def restore_project(project_id: ProjectIdPath) -> Project:
    not_implemented()


@router.get(
    "/{project_id}/sandboxes",
    summary="List a project's sandboxes",
    description="The project's sandbox pool, live from Kubernetes, with the agents in each.",
    responses={
        200: {"description": "The project's sandboxes."},
        **errors({404: "Project not found."}),
    },
)
def list_project_sandboxes(
    project_id: ProjectIdPath, limit: Limit = DEFAULT_LIMIT, cursor: Cursor = None
) -> SandboxList:
    not_implemented()
