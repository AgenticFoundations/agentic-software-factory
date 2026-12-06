from fastapi import APIRouter

from asf_control_plane.dependencies import SessionDep
from asf_control_plane.health import service
from asf_control_plane.health.errors import DatabaseUnavailableError
from asf_control_plane.health.schemas import HealthResponse
from asf_control_plane.responses import error_responses

router = APIRouter(tags=["health"])


@router.get(
    "/healthz",
    summary="Health check",
    description="`ok` while the process runs. Does not check the model gateway or the database.",
    responses={200: {"description": "The control plane is running."}},
)
async def healthz() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get(
    "/readyz",
    summary="Readiness check",
    description=(
        "`ok` when the control plane can serve requests: its database answers. "
        "Does not check the model gateway."
    ),
    responses={
        200: {"description": "The control plane is ready."},
        **error_responses({503: DatabaseUnavailableError.detail}),
    },
)
def readyz(session: SessionDep) -> HealthResponse:
    service.check_database(session)
    return HealthResponse(status="ok")
