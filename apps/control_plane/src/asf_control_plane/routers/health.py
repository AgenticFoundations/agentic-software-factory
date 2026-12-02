from fastapi import APIRouter

from asf_control_plane.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get(
    "/healthz",
    summary="Health check",
    description="Returns `ok` if the control plane is running. Does not check the model.",
    responses={200: {"description": "The service is running."}},
)
async def healthz() -> HealthResponse:
    return HealthResponse(status="ok")
