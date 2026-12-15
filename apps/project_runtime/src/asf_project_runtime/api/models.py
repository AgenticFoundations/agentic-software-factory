from typing import Annotated

from fastapi import APIRouter, Depends, Request

from asf_project_runtime.agents import service
from asf_project_runtime.agents.service import Model
from asf_project_runtime.api import schemas

router = APIRouter()


def get_request_model(request: Request) -> Model:
    return request.app.state.model


@router.post(
    "/ask-model",
    summary="Ask the model a question",
    description="Sends one prompt to the project's default model and returns its answer. "
    "Temporary, for testing model access until agents can chat.",
    responses={
        200: {"description": "The model answered."},
        404: {"description": "The project has no agent with this `agent_id`."},
        502: {
            "description": "The gateway rejected the request (bad key, unknown model), or the "
            "model gave no usable answer (e.g. `max_tokens` used up)."
        },
        503: {"description": "Model unreachable, overloaded or rate-limited; retry later."},
    },
)
async def ask_model(
    body: schemas.AskRequest, model: Annotated[Model, Depends(get_request_model)]
) -> schemas.AskResponse:
    result = await service.ask(
        model, body.prompt, agent_id=body.agent_id, max_tokens=body.max_tokens
    )
    return schemas.AskResponse(output=result.output, model_alias=result.model_alias)
