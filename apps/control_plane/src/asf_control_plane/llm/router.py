from asf_model_client import (
    GatewayRejectedError,
    MaxTokensReachedError,
    ModelAnswerUnusableError,
    ModelTemporarilyUnavailableError,
    PromptTooLongError,
)
from fastapi import APIRouter
from fastapi.exceptions import RequestValidationError

from asf_control_plane.dependencies import RoleModelFactoryDep
from asf_control_plane.llm import service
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
            PromptTooLongError,
        ),
    },
)
async def ping_model(
    body: PingRequest,
    role_model_factory: RoleModelFactoryDep,
) -> PingResponse:
    model = role_model_factory(body.role)
    result = await service.ping_model(model, body)
    return PingResponse(
        output=result.output,
        model_alias=model.model_name,
        finish_reason=result.response.finish_reason,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
    )
