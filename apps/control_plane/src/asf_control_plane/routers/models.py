from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelAPIError

from asf_control_plane.dependencies import ModelFactory, get_model_factory
from asf_control_plane.schemas.common import ErrorResponse
from asf_control_plane.schemas.models import PingRequest, PingResponse

router = APIRouter(tags=["models"])


@router.post(
    "/ping-model",
    summary="Send a test message to a model",
    description=(
        "Sends one message to the model configured for `role` and returns its answer "
        "and token usage. Use it to check that the model gateway is reachable."
    ),
    responses={
        200: {"description": "The model answered."},
        422: {"description": "The request body is invalid."},
        503: {"model": ErrorResponse, "description": "The model could not be reached."},
    },
)
async def ping_model(
    body: PingRequest, model_factory: Annotated[ModelFactory, Depends(get_model_factory)]
) -> PingResponse:
    model = model_factory(body.role)
    try:
        result = await Agent(model).run(
            body.message, model_settings={"max_tokens": body.max_tokens}
        )
    except ModelAPIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return PingResponse(
        output=result.output,
        model=model.model_name,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
    )
