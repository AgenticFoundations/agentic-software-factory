from fastapi import APIRouter

from asf_project_runtime.api import schemas

router = APIRouter()


@router.get(
    "/healthz",
    summary="Health check",
    description="`ok` while the runtime process runs.",
    responses={200: {"description": "The runtime is running."}},
)
async def healthz() -> schemas.HealthResponse:
    return schemas.HealthResponse(status="ok")
