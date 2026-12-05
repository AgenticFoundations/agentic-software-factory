from fastapi import APIRouter

from asf_control_plane.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get(
    "/healthz",
    summary="Health check",
    description="`ok` while the process runs. Does not check the model or the database.",
    responses={200: {"description": "The control plane is running."}},
)
async def healthz() -> HealthResponse:
    return HealthResponse(status="ok")
