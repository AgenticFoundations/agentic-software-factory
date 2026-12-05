import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from asf_control_plane.dependencies import get_session
from asf_control_plane.routers.responses import error_responses
from asf_control_plane.schemas.health import HealthResponse

router = APIRouter(tags=["health"])
log = logging.getLogger(__name__)

DATABASE_CHECK_FAILED = "The database check failed."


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
        **error_responses({503: DATABASE_CHECK_FAILED}),
    },
)
def readyz(session: Annotated[Session, Depends(get_session)]) -> HealthResponse:
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        log.warning("Database check failed", exc_info=exc)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, DATABASE_CHECK_FAILED) from exc
    return HealthResponse(status="ok")
