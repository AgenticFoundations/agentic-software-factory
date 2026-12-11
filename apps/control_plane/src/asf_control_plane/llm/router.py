from typing import Annotated

from fastapi import APIRouter, Depends

from asf_control_plane.dependencies import RoleModelFactory, get_role_model_factory
from asf_control_plane.llm import service
from asf_control_plane.llm.errors import GatewayRejectedError, ModelTemporarilyUnavailableError
from asf_control_plane.llm.schemas import PingRequest, PingResponse
from asf_control_plane.responses import (
    VALIDATION_ERROR_RESPONSE,
    error_response,
    error_responses,
)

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
            {
                422: VALIDATION_ERROR_RESPONSE,
                502: error_response(
                    502,
                    "Gateway rejected the request (bad key, unknown alias, prompt too long), or "
                    "the model gave no usable answer (e.g. `max_tokens` used up).",
                    GatewayRejectedError.detail,
                ),
                503: error_response(
                    503,
                    "Model unreachable, overloaded or rate-limited; retry later.",
                    ModelTemporarilyUnavailableError.detail,
                ),
            }
        ),
    },
)
async def ping_model(
    body: PingRequest,
    role_model_factory: Annotated[RoleModelFactory, Depends(get_role_model_factory)],
) -> PingResponse:
    return await service.ping_model(role_model_factory(body.role), body)
