"""Chat with the project's chat agents over AG-UI, one turn per request."""

from collections.abc import AsyncGenerator, AsyncIterator, Sequence
from contextlib import aclosing
from dataclasses import dataclass
from uuid import UUID

from ag_ui.core import BaseEvent, Message, RunAgentInput, ToolMessage, UserMessage
from asf_contracts.capabilities import CHAT
from pydantic_ai.messages import ModelRequest, UserContent, UserPromptPart, sanitize_messages
from pydantic_ai.ui import NativeEvent
from pydantic_ai.ui.ag_ui import AGUIAdapter

from asf_project_runtime.agents.agent_registry import AgentRegistry, ProjectAgent
from asf_project_runtime.chats.errors import AgentCannotChatError, EmptyMessageError
from asf_project_runtime.chats.event_stream import ChatEventStream
from asf_project_runtime.engine.engine import RunRequest

# What a turn carries: what the user typed, or their response to one of the agent's questions.
type TurnMessage = UserMessage | ToolMessage


@dataclass(frozen=True)
class Chat:
    messages: list[Message]
    # The run the conversation ends with, which the client's next turn continues from.
    last_run_id: str | None


def chat_agent(registry: AgentRegistry, agent_id: UUID) -> ProjectAgent:
    agent = registry.get_agent(agent_id)
    if CHAT not in agent.definition.capabilities:
        raise AgentCannotChatError
    return agent


async def start_chat(
    agent: ProjectAgent, run_input: RunAgentInput, message: TurnMessage
) -> AsyncGenerator[BaseEvent]:
    """Check the turn and return its AG-UI events; the turn runs when they're read."""
    run = await agent.start_run(
        RunRequest(
            conversation_id=run_input.thread_id,
            run_id=run_input.run_id,
            parent_run_id=run_input.parent_run_id,
            prompt=_prompt(message) if isinstance(message, UserMessage) else None,
            responses={message.tool_call_id: _response(message)}
            if isinstance(message, ToolMessage)
            else {},
        )
    )
    return _events(run_input, run)


async def history(agent: ProjectAgent, thread_id: str) -> Chat:
    entries = await agent.history(thread_id)
    # Each stored message keeps its id for good, so a message is named the same on every load;
    # one stored message can become several AG-UI messages, such as two tool results.
    messages = [
        message.model_copy(update={"id": f"{entry.id}-{index}"})
        for entry in entries
        for index, message in enumerate(AGUIAdapter.dump_messages([entry.message]))
    ]
    return Chat(messages=messages, last_run_id=entries[-1].message.run_id)


def _prompt(message: UserMessage) -> str | Sequence[UserContent]:
    # AG-UI content becomes the model's content, cleaned as any untrusted input. The loader takes a
    # whole history, here of one message; its request is rebuilt without the metadata the loader
    # writes, which the cleaning would warn about.
    requests = [m for m in AGUIAdapter.load_messages([message]) if isinstance(m, ModelRequest)]
    cleaned = sanitize_messages([ModelRequest(parts=request.parts) for request in requests])
    prompt = next(
        (p.content for r in cleaned for p in r.parts if isinstance(p, UserPromptPart)), ""
    )
    # Empty as sent, or once cleaning removed everything in it.
    if not prompt or (isinstance(prompt, str) and not prompt.strip()):
        raise EmptyMessageError
    return prompt


def _response(message: ToolMessage) -> str | None:
    # A failed tool result declines, as AG-UI clients report a tool the user refused.
    # Content parts aren't JSON text, so they fail as any other malformed response does.
    if message.error is not None:
        return None
    return message.content if isinstance(message.content, str) else ""


async def _events(
    run_input: RunAgentInput, run: AsyncGenerator[NativeEvent]
) -> AsyncGenerator[BaseEvent]:
    # Both closed at once when the client goes away, so the run stops then rather than whenever
    # the generators are collected.
    async with aclosing(run):
        events = ChatEventStream(run_input).transform_stream(run)
        try:
            async for event in events:
                yield event
        finally:
            await _close(events)


async def _close(events: AsyncIterator[object]) -> None:
    if isinstance(events, AsyncGenerator):
        await events.aclose()
