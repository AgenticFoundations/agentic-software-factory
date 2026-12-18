from asf_model_client import (
    GatewayRejectedError,
    MaxTokensReachedError,
    ModelAnswerUnusableError,
    ModelTemporarilyUnavailableError,
)
from fastapi import APIRouter
from fastapi.exceptions import RequestValidationError

from asf_project_runtime.agents import service
from asf_project_runtime.agents.errors import AgentNotFoundError, AgentRunTimedOutError
from asf_project_runtime.api import schemas
from asf_project_runtime.api.dependencies import AgentsPathDep, ModelDep, SandboxRunnerDep
from asf_project_runtime.api.responses import error_responses
from asf_project_runtime.sandboxes.errors import (
    ProjectHasNoReadySandboxError,
    SandboxesNotSetUpError,
    SandboxNotReadyError,
    SandboxServiceRejectedError,
    SandboxServiceUnreachableError,
    UnknownSandboxError,
)

router = APIRouter()


@router.post(
    "/ask-model",
    summary="Ask the project's agent to do a task in a sandbox",
    description="Runs one prompt as an agent with file and shell tools working in one of the "
    "project's sandboxes: it can create, read, edit and delete files and run commands there. "
    "Uses the project's oldest ready sandbox unless one is named; the files it leaves stay in "
    "that sandbox. Answers when the run ends, within 270 seconds, and keeps no memory of the "
    "conversation beyond its sandbox. Temporary, until agents can chat.",
    responses={
        200: {"description": "The agent answered; `tool_calls` lists what it did."},
        **error_responses(
            AgentNotFoundError,
            AgentRunTimedOutError,
            RequestValidationError,
            GatewayRejectedError,
            MaxTokensReachedError,
            ModelAnswerUnusableError,
            ModelTemporarilyUnavailableError,
            SandboxesNotSetUpError,
            ProjectHasNoReadySandboxError,
            UnknownSandboxError,
            SandboxNotReadyError,
            SandboxServiceUnreachableError,
            SandboxServiceRejectedError,
        ),
    },
)
async def ask_model(
    body: schemas.AskRequest,
    model: ModelDep,
    agents_path: AgentsPathDep,
    sandboxes: SandboxRunnerDep,
) -> schemas.AskResponse:
    result = await service.ask(
        model,
        service.AskTask(
            prompt=body.prompt,
            agent_id=body.agent_id,
            sandbox_id=body.sandbox_id,
            max_tokens=body.max_tokens,
        ),
        sandboxes=sandboxes,
        agents_path=agents_path,
    )
    return schemas.AskResponse(
        output=result.output,
        model_alias=model.model_name,
        sandbox_id=result.sandbox_id,
        tool_calls=[
            schemas.ToolCallRecord(name=call.name, args=call.args, result=call.result)
            for call in result.tool_calls
        ],
    )
