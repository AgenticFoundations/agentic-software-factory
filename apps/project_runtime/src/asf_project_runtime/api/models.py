from asf_model_client import (
    GatewayRejectedError,
    MaxTokensReachedError,
    ModelAnswerUnusableError,
    ModelTemporarilyUnavailableError,
)
from fastapi import APIRouter
from fastapi.exceptions import RequestValidationError

from asf_project_runtime.agents import service
from asf_project_runtime.agents.errors import AgentNotFoundError
from asf_project_runtime.api import schemas
from asf_project_runtime.api.dependencies import AgentsPathDep, ModelDep
from asf_project_runtime.api.responses import error_responses

router = APIRouter()


@router.post(
    "/ask-model",
    summary="Ask the model a question",
    description="Sends one prompt to the project's default model and returns its answer. "
    "Temporary, for testing model access until agents can chat.",
    responses={
        200: {"description": "The model answered."},
        **error_responses(
            AgentNotFoundError,
            RequestValidationError,
            GatewayRejectedError,
            MaxTokensReachedError,
            ModelAnswerUnusableError,
            ModelTemporarilyUnavailableError,
        ),
    },
)
async def ask_model(
    body: schemas.AskRequest, model: ModelDep, agents_path: AgentsPathDep
) -> schemas.AskResponse:
    result = await service.ask(
        model,
        body.prompt,
        agents_path=agents_path,
        agent_id=body.agent_id,
        max_tokens=body.max_tokens,
    )
    return schemas.AskResponse(output=result.output, model_alias=result.model_alias)
