from collections.abc import AsyncGenerator, AsyncIterator
from pathlib import Path
from uuid import UUID, uuid4

from ag_ui.core import (
    BaseEvent,
    MessagesSnapshotEvent,
    RunAgentInput,
    RunFinishedEvent,
    RunStartedEvent,
)
from asf_contracts.agents import PublishedAgent
from asf_model_client import translate_model_errors
from pydantic_ai.conversation_store import ConversationStore
from pydantic_ai.models import Model
from pydantic_ai.ui import NativeEvent
from pydantic_ai.usage import UsageLimits

from asf_project_runtime.agents.service import build_agent, get_agent
from asf_project_runtime.chats.adapter import ChatAdapter
from asf_project_runtime.chats.errors import AgentCannotChatError, ConversationNotFoundError
from asf_project_runtime.tools import ToolRegistry

CHAT = "chat"
# Bounds one turn on the shared gateway; the stream's keep-alive holds the connection meanwhile.
TURN_SECONDS = 600
# PydanticAI's own default, per turn: a run counts on from its conversation's usage, so the
# default alone would cap the whole conversation.
TURN_REQUESTS = 50


def chat_agent(agents_path: Path | None, agent_id: UUID) -> PublishedAgent:
    agent = get_agent(agents_path, agent_id)
    if CHAT not in agent.capabilities:
        raise AgentCannotChatError
    return agent


async def check_thread(store: ConversationStore, thread_id: str, agent: PublishedAgent) -> None:
    # Thread ids come from the client: another agent's conversation is refused, never continued.
    record = await store.read_record(thread_id)
    if record is not None and record.scope != _scope(agent):
        raise ConversationNotFoundError


async def chat(
    model: Model,
    tools: ToolRegistry,
    agent: PublishedAgent,
    run_input: RunAgentInput,
    *,
    store: ConversationStore,
) -> AsyncGenerator[BaseEvent]:
    # The history is the stored conversation; of the client's messages only its new turn is read.
    # A turn is saved only when it finishes, so one cut off by a disconnect leaves no trace.
    adapter = ChatAdapter(
        agent=build_agent(model, tools, agent),
        run_input=run_input,
        conversation_store=store,
        conversation_scope=_scope(agent),
    )
    record = await store.read_record(run_input.thread_id)
    carried = record.usage.requests if record is not None else 0
    native = adapter.run_stream_native(
        timeout=TURN_SECONDS, usage_limits=UsageLimits(request_limit=carried + TURN_REQUESTS)
    )
    events = adapter.transform_stream(_translated(native))
    try:
        async for event in events:
            yield event
    finally:
        await _close(events)


async def history(
    store: ConversationStore, agent: PublishedAgent, thread_id: str
) -> list[BaseEvent]:
    conversation = await store.load(thread_id, scope=_scope(agent))
    if conversation is None:
        raise ConversationNotFoundError
    messages = ChatAdapter.dump_messages(conversation.messages)
    # Reading runs nothing, but AG-UI frames every message set in a run.
    run_id = str(uuid4())
    return [
        RunStartedEvent(thread_id=thread_id, run_id=run_id),
        MessagesSnapshotEvent(messages=messages),
        RunFinishedEvent(thread_id=thread_id, run_id=run_id),
    ]


def _scope(agent: PublishedAgent) -> str:
    return str(agent.id)


async def _translated(events: AsyncIterator[NativeEvent]) -> AsyncIterator[NativeEvent]:
    try:
        with translate_model_errors():
            async for event in events:
                yield event
    finally:
        await _close(events)


async def _close(events: AsyncIterator[object]) -> None:
    # Closed at once when the client goes away, so the run stops then rather than whenever the
    # generator is collected.
    if isinstance(events, AsyncGenerator):
        await events.aclose()
