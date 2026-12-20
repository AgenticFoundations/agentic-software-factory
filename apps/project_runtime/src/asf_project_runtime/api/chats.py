from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from ag_ui.core import BaseEvent, RunAgentInput
from asf_contracts.agents import PublishedAgent
from fastapi import APIRouter, Depends, Path, Request
from fastapi.exceptions import RequestValidationError
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import ValidationError
from pydantic_ai.ui import DEFAULT_ALLOWED_CONTENT_TYPES
from pydantic_ai.ui.ag_ui import AGUIAdapter

from asf_project_runtime.agents.errors import AgentNotFoundError
from asf_project_runtime.api.dependencies import (
    AgentsPathDep,
    ConversationStoreDep,
    ModelDep,
    ToolsDep,
)
from asf_project_runtime.api.responses import error_responses
from asf_project_runtime.chats import service
from asf_project_runtime.chats.errors import (
    AgentCannotChatError,
    ConversationNotFoundError,
    NotJsonError,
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
    agents_path: AgentsPathDep,
) -> PublishedAgent:
    return service.chat_agent(agents_path, agent_id)


ChatAgentDep = Annotated[PublishedAgent, Depends(chat_agent)]


async def chat_input(
    request: Request, agent: ChatAgentDep, store: ConversationStoreDep
) -> RunAgentInput:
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
    # PydanticAI refuses these with a conversation store, and only once the stream has started.
    if run_input.thread_id in RESERVED_THREAD_IDS:
        raise RequestValidationError(
            [
                {
                    "type": "value_error",
                    "loc": ("body", "threadId"),
                    "msg": "A thread id can't be empty or `new`.",
                    "input": run_input.thread_id,
                }
            ]
        )
    await service.check_thread(store, run_input.thread_id, agent)
    return run_input


ChatInputDep = Annotated[RunAgentInput, Depends(chat_input)]


async def chat_history(
    thread_id: Annotated[
        str,
        Path(
            description="The conversation's id, as the client named it in its chat turns.",
            examples=["0f8fad5b-d9cb-469f-a165-70867728950e"],
        ),
    ],
    agent: ChatAgentDep,
    store: ConversationStoreDep,
) -> list[BaseEvent]:
    return await service.history(store, agent, thread_id)


ChatHistoryDep = Annotated[list[BaseEvent], Depends(chat_history)]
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
        "One chat turn over AG-UI, streamed as server-sent events. Send only the new turn; "
        "resending an earlier user message, with its id, replaces that turn and the ones after "
        "it. The agent's tools are fixed: tools the client sends are ignored. A client tool call "
        "ends the turn: send its result as a `tool` message in the next turn. A turn that ends in "
        "`RUN_ERROR` or whose stream breaks off is not saved: send it again."
    ),
    responses={
        200: {"description": "The turn's AG-UI events."},
        **error_responses(
            AgentNotFoundError,
            AgentCannotChatError,
            ConversationNotFoundError,
            NotJsonError,
            RequestValidationError,
        ),
    },
)
async def chat(
    agent: ChatAgentDep,
    run_input: ChatInputDep,
    model: ModelDep,
    tools: ToolsDep,
    store: ConversationStoreDep,
) -> AsyncIterator[ServerSentEvent]:
    async for event in service.chat(model, tools, agent, run_input, store=store):
        yield ServerSentEvent(raw_data=event.model_dump_json(by_alias=True))


@router.get(
    "/agents/{agent_id}/chat/{thread_id}",
    response_class=EventSourceResponse,
    summary="Load a chat with an agent",
    description=(
        "The conversation's messages up to its last finished turn, as one AG-UI run: "
        "`RUN_STARTED`, `MESSAGES_SNAPSHOT`, `RUN_FINISHED`."
    ),
    responses={
        200: {"description": "The conversation, as AG-UI events."},
        **error_responses(
            AgentNotFoundError,
            AgentCannotChatError,
            ConversationNotFoundError,
            RequestValidationError,
        ),
    },
)
async def get_chat(history: ChatHistoryDep) -> AsyncIterator[ServerSentEvent]:
    for event in history:
        yield ServerSentEvent(raw_data=event.model_dump_json(by_alias=True))
