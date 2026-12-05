"""Projects and their sandboxes. Lifecycle only: running tools happens runtime -> sandbox."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Response, status

from asf_control_plane.cluster import Cluster
from asf_control_plane.cluster.manifests import namespace_name
from asf_control_plane.dependencies import get_cluster
from asf_control_plane.schemas.common import ErrorResponse
from asf_control_plane.schemas.projects import (
    PROJECT_ID_PATTERN,
    ProjectCreate,
    ProjectResponse,
    SandboxList,
    SandboxResponse,
)

router = APIRouter(prefix="/projects", tags=["projects"])

ClusterDep = Annotated[Cluster, Depends(get_cluster)]
ProjectIdPath = Annotated[
    str, Path(description="The project's id.", examples=["demo"], pattern=PROJECT_ID_PATTERN)
]
SandboxNamePath = Annotated[
    str, Path(description="The sandbox's name.", examples=["sandbox-7xk2p"])
]


def errors(*codes: int) -> dict[int | str, dict[str, Any]]:
    descriptions = {
        404: "The project (or sandbox) doesn't exist.",
        409: "Conflict: the project exists already, or its sandbox limit is reached.",
        502: "The cluster rejected the request.",
        503: "The cluster is unreachable.",
        504: "The sandbox did not become ready in time.",
    }
    return {code: {"model": ErrorResponse, "description": descriptions[code]} for code in codes}


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create a project",
    description=(
        "Creates the project's namespace with Pod Security `restricted`, a deny-all network "
        "policy, a quota of `max_sandboxes` sandboxes, a `runtime` service account that may "
        "exec only in this namespace, and a workspace volume for the project's files."
    ),
    responses={201: {"description": "Project created."}, **errors(409, 502, 503)},
)
def create_project(body: ProjectCreate, cluster: ClusterDep) -> ProjectResponse:
    cluster.create_project(body.project_id, body.max_sandboxes)
    return ProjectResponse(
        project_id=body.project_id,
        namespace=namespace_name(body.project_id),
        max_sandboxes=body.max_sandboxes,
    )


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a project",
    description="Deletes the project's namespace and everything in it, including its files.",
    responses={204: {"description": "Deletion started."}, **errors(404, 502, 503)},
)
def delete_project(project_id: ProjectIdPath, cluster: ClusterDep) -> Response:
    cluster.delete_project(project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{project_id}/sandboxes",
    status_code=status.HTTP_201_CREATED,
    summary="Create a sandbox",
    description=(
        "Starts a hardened sandbox pod (non-root, read-only root filesystem, no network) with "
        "the project's workspace mounted at `/workspace`, and waits until it is running."
    ),
    responses={201: {"description": "Sandbox running."}, **errors(404, 409, 502, 503, 504)},
)
def create_sandbox(project_id: ProjectIdPath, cluster: ClusterDep) -> SandboxResponse:
    sandbox = cluster.create_sandbox(project_id)
    return SandboxResponse(name=sandbox.name, phase=sandbox.phase)


@router.get(
    "/{project_id}/sandboxes",
    summary="List sandboxes",
    description="Lists the project's sandboxes and their pod phase.",
    responses={200: {"description": "The project's sandboxes."}, **errors(404, 502, 503)},
)
def list_sandboxes(project_id: ProjectIdPath, cluster: ClusterDep) -> SandboxList:
    return SandboxList(
        sandboxes=[
            SandboxResponse(name=sandbox.name, phase=sandbox.phase)
            for sandbox in cluster.list_sandboxes(project_id)
        ]
    )


@router.delete(
    "/{project_id}/sandboxes/{name}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a sandbox",
    description="Deletes the sandbox pod. The project's files stay in its workspace volume.",
    responses={204: {"description": "Deletion started."}, **errors(404, 502, 503)},
)
def delete_sandbox(
    project_id: ProjectIdPath, name: SandboxNamePath, cluster: ClusterDep
) -> Response:
    cluster.delete_sandbox(project_id, name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
