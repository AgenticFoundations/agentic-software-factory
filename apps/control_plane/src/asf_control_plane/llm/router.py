from fastapi import APIRouter
from fastapi.exceptions import RequestValidationError

from asf_control_plane.dependencies import RoleModelFactoryDep
from asf_control_plane.llm import service
from asf_control_plane.llm.errors import (
    GatewayRejectedError,
    MaxTokensReachedError,
    ModelAnswerUnusableError,
    ModelTemporarilyUnavailableError,
)
from asf_control_plane.llm.schemas import PingRequest, PingResponse
from asf_control_plane.responses import error_responses

router = APIRouter(tags=["llm"])


@router.post(
    "/ping-model",
    summary="Send a test message to a model",
    description=(
        "Sends one prompt to the model for `role` and returns its answer and token usage. "
        "Checks that the gateway is reachable."
    ),
    responses={
        200: {"description": "The model answered."},
        **error_responses(
            RequestValidationError,
            GatewayRejectedError,
            MaxTokensReachedError,
            ModelAnswerUnusableError,
            ModelTemporarilyUnavailableError,
        ),
    },
)
async def ping_model(
    body: PingRequest,
    role_model_factory: RoleModelFactoryDep,
) -> PingResponse:
    return await service.ping_model(role_model_factory(body.role), body)
