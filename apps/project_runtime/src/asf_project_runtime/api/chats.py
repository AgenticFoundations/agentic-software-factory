from collections.abc import AsyncGenerator, AsyncIterator
from typing import Annotated
from uuid import UUID

from ag_ui.core import BaseEvent, Message, ToolMessage, UserMessage
from fastapi import APIRouter, Depends, Path, Request
from fastapi.exceptions import RequestValidationError
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import ValidationError
from pydantic_ai.ui import DEFAULT_ALLOWED_CONTENT_TYPES
from pydantic_ai.ui.ag_ui import AGUIAdapter

from asf_project_runtime.agents.agent_registry import ServedAgent
from asf_project_runtime.agents.errors import AgentNotFoundError
from asf_project_runtime.api import schemas
from asf_project_runtime.api.dependencies import AgentRegistryDep, SupervisorDep
from asf_project_runtime.api.responses import error_responses
from asf_project_runtime.chats import service
from asf_project_runtime.chats.errors import AgentCannotChatError, EmptyMessageError, NotJsonError
from asf_project_runtime.engine.errors import (
    ConversationChangedError,
    ConversationNotFoundError,
    InvalidUserResponseError,
    RunIdTakenError,
)

router = APIRouter()

RESERVED_THREAD_IDS = frozenset({"", "new"})


def chat_agent(
    agent_id: Annotated[
        UUID,
        Path(
            description="Id of one of the project's agents with the `chat` capability.",
            examples=["5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f"],
        ),
    ],
    registry: AgentRegistryDep,
) -> ServedAgent:
    return service.chat_agent(registry, agent_id)


ChatAgentDep = Annotated[ServedAgent, Depends(chat_agent)]


# A dependency, so a turn the agent refuses gets its status before the stream starts.
async def chat_turn(
    request: Request, agent: ChatAgentDep, supervisor: SupervisorDep
) -> AsyncGenerator[BaseEvent]:
    # Only JSON, as PydanticAI's own request handling allows: a cross-site page can send other
    # types without the browser asking first.
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if media_type not in DEFAULT_ALLOWED_CONTENT_TYPES:
        raise NotJsonError
    # AG-UI's own parser, which also takes content from newer clients.
    try:
        run_input = AGUIAdapter.build_run_input(await request.body())
    except ValidationError as exc:
        raise RequestValidationError(
            [
                {**error, "loc": ("body", *error["loc"])}
                for error in exc.errors(include_url=False, include_context=False)
            ]
        ) from exc
    # PydanticAI takes `new` to mean a conversation under a fresh id, which the client could never
    # load again, and an empty id names no conversation.
    if run_input.thread_id in RESERVED_THREAD_IDS:
        raise _invalid("threadId", "A thread id can't be empty or `new`.", run_input.thread_id)
    if not run_input.run_id:
        raise _invalid("runId", "A run id can't be empty.", run_input.run_id)
    return await service.start_chat(agent, run_input, _turn(run_input.messages), supervisor)


def _turn(messages: list[Message]) -> service.Turn:
    responses = [message for message in messages if isinstance(message, ToolMessage)]
    match messages:
        case [UserMessage() as message]:
            return message
        case [_, *_] if (
            len(responses)
            == len(messages)
            == len({response.tool_call_id for response in responses})
        ):
            return responses
        case _:
            raise _invalid(
                "messages",
                "A turn carries one `user` message alone, or one `tool` message for each "
                "question it responds to.",
                [message.role for message in messages],
            )


def _invalid(field: str, message: str, value: object) -> RequestValidationError:
    return RequestValidationError(
        [{"type": "value_error", "loc": ("body", field), "msg": message, "input": value}]
    )


ChatTurnDep = Annotated[AsyncGenerator[BaseEvent], Depends(chat_turn)]


RUN_AGENT_INPUT = {
    "requestBody": {
        "required": True,
        "description": "An AG-UI `RunAgentInput`.",
        "content": {
            "application/json": {
                "schema": {
                    "type": "object",
                    "externalDocs": {
                        "description": "AG-UI `RunAgentInput`",
                        "url": "https://docs.ag-ui.com/sdk/js/core/types#runagentinput",
                    },
                }
            }
        },
    }
}


@router.post(
    "/agents/{agent_id}/chat",
    response_class=EventSourceResponse,
    summary="Chat with an agent",
    openapi_extra=RUN_AGENT_INPUT,
    description=(
        "Sends one turn of a chat with the agent and streams the agent's run back as AG-UI "
        "events. The body is a `RunAgentInput` with one `user` message, or one `tool` message "
        "per question it responds to: `toolCallId` names the question's tool call, `content` is "
        "the response as JSON (formats in the schemas marked `x-interaction`), `error` declines. "
        "Questions left without a response are declined. `parentRunId` is the run the "
        "conversation last ended with (omit it for a new conversation), and `runId` is new for "
        "every turn. A turn that ends in `RUN_ERROR` or breaks off isn't saved: send it again "
        "with the same `parentRunId`."
    ),
    responses={
        200: {"description": "The turn's AG-UI events."},
        **error_responses(
            AgentNotFoundError,
            AgentCannotChatError,
            ConversationNotFoundError,
            ConversationChangedError,
            RunIdTakenError,
            NotJsonError,
            EmptyMessageError,
            InvalidUserResponseError,
            RequestValidationError,
        ),
    },
)
async def chat(turn: ChatTurnDep) -> AsyncIterator[ServerSentEvent]:
    async for event in turn:
        yield ServerSentEvent(raw_data=event.model_dump_json(by_alias=True))


@router.get(
    "/agents/{agent_id}/chat/{thread_id}",
    summary="Load a chat with an agent",
    description=(
        "The conversation's messages up to its last finished turn, as AG-UI messages; loading "
        "never runs the agent. A turn still running, or one that failed or was cut off, isn't in "
        "it."
    ),
    responses={
        200: {"description": "The conversation's messages and the run it last ended with."},
        **error_responses(
            AgentNotFoundError,
            AgentCannotChatError,
            ConversationNotFoundError,
            RequestValidationError,
        ),
    },
)
async def get_chat(
    thread_id: Annotated[
        str,
        Path(
            description="The conversation's id, as the client named it in its chat turns.",
            examples=["0f8fad5b-d9cb-469f-a165-70867728950e"],
        ),
    ],
    agent: ChatAgentDep,
) -> schemas.ChatHistory:
    chat = await service.history(agent, thread_id)
    return schemas.ChatHistory(
        messages=[message.model_dump(mode="json", by_alias=True) for message in chat.messages],
        last_run_id=chat.last_run_id,
    )
