from collections.abc import AsyncGenerator, AsyncIterator, Sequence
from contextlib import aclosing
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

import anyio
import structlog
from ag_ui.core import BaseEvent, Message, RunAgentInput, ToolMessage, UserMessage
from asf_contracts.capabilities import CHAT
from pydantic_ai.messages import ModelRequest, UserContent, UserPromptPart, sanitize_messages
from pydantic_ai.ui import NativeEvent
from pydantic_ai.ui.ag_ui import AGUIAdapter

from asf_project_runtime.agents.agent_registry import AgentRegistry, ServedAgent
from asf_project_runtime.chats.errors import AgentCannotChatError, EmptyMessageError
from asf_project_runtime.chats.event_stream import ChatEventStream
from asf_project_runtime.engine.engine import RunRequest
from asf_project_runtime.tools.run_work import RunWork
from asf_project_runtime.workgraph.base import Emitted, Event

log = structlog.stdlib.get_logger(__name__)

type Turn = UserMessage | list[ToolMessage]


class EventSink(Protocol):
    async def emit(self, emitted: Sequence[Emitted], emitted_by: str) -> Sequence[Event]: ...


@dataclass(frozen=True)
class Chat:
    messages: list[Message]
    last_run_id: str | None


def chat_agent(registry: AgentRegistry, agent_id: UUID) -> ServedAgent:
    agent = registry.get_agent(agent_id)
    if CHAT not in agent.definition.capabilities:
        raise AgentCannotChatError
    return agent


async def start_chat(
    agent: ServedAgent, run_input: RunAgentInput, turn: Turn, sink: EventSink
) -> AsyncGenerator[BaseEvent]:
    run_work = RunWork()
    run = await agent.start_run(
        RunRequest(
            conversation_id=run_input.thread_id,
            run_id=run_input.run_id,
            parent_run_id=run_input.parent_run_id,
            prompt=_prompt(turn) if isinstance(turn, UserMessage) else None,
            responses={}
            if isinstance(turn, UserMessage)
            else {response.tool_call_id: _response(response) for response in turn},
            run_work=run_work,
        )
    )
    return _events(run_input, run, run_work, sink, agent.definition.name)


async def history(agent: ServedAgent, thread_id: str) -> Chat:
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
    run_input: RunAgentInput,
    run: AsyncGenerator[NativeEvent],
    run_work: RunWork,
    sink: EventSink,
    agent: str,
) -> AsyncGenerator[BaseEvent]:
    try:
        # Both closed at once when the client goes away, so the run stops then rather than
        # whenever the generators are collected.
        async with aclosing(run):
            events = ChatEventStream(run_input).transform_stream(run)
            try:
                async for event in events:
                    yield event
            finally:
                await _close(events)
    finally:
        # Even once the client has gone, which cancels the stream: the turn is saved, so its
        # events belong to the work.
        if run_work.saved and run_work.emitted:
            with anyio.CancelScope(shield=True):
                await _flush(run_work, sink, agent)


async def _flush(run_work: RunWork, sink: EventSink, agent: str) -> None:
    try:
        await sink.emit(run_work.emitted, agent)
    except Exception:
        # The user has seen the turn finish; the stream still ends cleanly.
        log.exception("chat_events_lost", log_id="b07c52", agent=agent)


async def _close(events: AsyncIterator[object]) -> None:
    if isinstance(events, AsyncGenerator):
        await events.aclose()
