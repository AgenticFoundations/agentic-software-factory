from collections.abc import AsyncGenerator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from asf_contracts.agents import PublishedAgent
from asf_contracts.capabilities import CHAT
from asf_model_client import translate_model_errors
from pydantic_ai import (
    Agent,
    AgentRunResult,
    AgentRunResultEvent,
    DeferredToolRequests,
    DeferredToolResults,
)
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.conversation import Conversation
from pydantic_ai.conversation_store import (
    ConversationConflict,
    ConversationEntry,
    ConversationStore,
)
from pydantic_ai.messages import ToolCallPart, UserContent
from pydantic_ai.models import Model
from pydantic_ai.settings import ModelSettings
from pydantic_ai.ui import NativeEvent
from pydantic_ai.usage import UsageLimits
from pydantic_ai_harness.report_remaining_budget import ReportRemainingBudget
from pydantic_ai_harness.shell import MAX_FOREGROUND_WAIT
from pydantic_ai_harness.system_reminders import Reminder, SystemReminders

from asf_project_runtime.capabilities.capability_registry import CapabilityRegistry
from asf_project_runtime.engine.errors import (
    ConversationChangedError,
    ConversationNotFoundError,
    InvalidUserResponseError,
    RunIdTakenError,
)
from asf_project_runtime.interactions.kinds import INTERACTIONS
from asf_project_runtime.run_work import RunWork
from asf_project_runtime.skills.skill_library import agent_skills
from asf_project_runtime.tools.tool_registry import ToolRegistry

# Bounds what each response can generate on the shared gateway.
MAX_TOKENS = 4096
# The default of one lets two malformed shell calls end the run.
TOOL_RETRIES = 3
# Above the shell's longest wait, so the shell times out first and returns the process's handles.
TOOL_SECONDS = MAX_FOREGROUND_WAIT + 30
# Bounds one run on the shared gateway.
RUN_SECONDS = 600
# PydanticAI's own default, per run: a run counts on from its conversation's usage, so the default
# alone would cap the whole conversation.
RUN_REQUESTS = 50
UNATTENDED = (
    "Nobody reads your replies in this run: do the work, then end it with the tool that records "
    "your result. Other tools may come before it."
)
# Long runs drift from their instructions; this often, an unattended run is told again how to end.
# Not a divisor of the run's requests: the last one may call no tool.
REMIND_EVERY = 15


@dataclass(frozen=True)
class RunRequest:
    conversation_id: str
    run_id: str
    # The run the caller last saw the conversation end with; `None` for a new conversation. A run
    # is saved all-or-nothing, so any other value means the caller's view is out of date.
    parent_run_id: str | None
    prompt: str | Sequence[UserContent] | None = None
    # The user's responses to the conversation's open interactions, by call id, as JSON text;
    # `None` declines. An open interaction without a response is declined, or superseded by the
    # prompt when there is one.
    responses: Mapping[str, str | None] = field(default_factory=dict[str, str | None])
    run_work: RunWork = field(default_factory=RunWork)
    # A run nobody watches can't ask the user, so it gets no `chat` and works on its own.
    attended: bool = True


def build_agent(
    model: Model,
    tools: ToolRegistry,
    capabilities: CapabilityRegistry,
    agent: PublishedAgent,
    *,
    attended: bool = True,
) -> Agent[RunWork, Any]:
    names = agent.capabilities if attended else tuple(c for c in agent.capabilities if c != CHAT)
    instructions = [agent.system_prompt]
    pacing: list[AbstractCapability[Any]] = []
    if not attended:
        instructions.append(UNATTENDED)
        # A run nobody watches must end on its own before its budget does.
        pacing = [
            SystemReminders(reminders=[Reminder(UNATTENDED, interval=REMIND_EVERY, tag=None)]),
            ReportRemainingBudget(),
        ]
    # Instructions, not a system prompt: each run sends the agent's current ones, not those its
    # history recorded, so a changed definition reaches conversations it already has.
    return Agent(
        model,
        deps_type=RunWork,
        # Asking the user ends the run with the call open; the user's response resumes it.
        output_type=[str, DeferredToolRequests],
        instructions=instructions,
        capabilities=[
            *capabilities.resolve(names),
            agent_skills(agent.skills),
            *pacing,
        ],
        toolsets=[tools.resolve(agent.tools, agent.tool_overrides)],
        retries={"tools": TOOL_RETRIES},
        tool_timeout=TOOL_SECONDS,
        model_settings=ModelSettings(max_tokens=MAX_TOKENS),
    )


class Engine:
    def __init__(
        self,
        model: Model,
        tools: ToolRegistry,
        capabilities: CapabilityRegistry,
        store: ConversationStore,
    ) -> None:
        self._model = model
        self._tools = tools
        self._capabilities = capabilities
        self._store = store

    async def start_run(
        self, agent: PublishedAgent, request: RunRequest
    ) -> AsyncGenerator[NativeEvent]:
        """Saved only once it finishes, so a run stopped midway leaves no trace."""
        # Conversation ids come from clients: another agent's conversation is refused, never
        # continued.
        record = await self._store.read_record(request.conversation_id)
        if record is not None and record.scope != _scope(agent):
            raise ConversationNotFoundError
        conversation = await self._store.load(request.conversation_id, scope=_scope(agent))
        if conversation is None:
            if request.parent_run_id is not None:
                raise ConversationNotFoundError
        else:
            if request.parent_run_id != conversation.messages[-1].run_id:
                raise ConversationChangedError
            # PydanticAI refuses a run id its history already has only once the run's events are
            # read; checked here so the caller is refused before the run starts.
            if any(message.run_id == request.run_id for message in conversation.messages):
                raise RunIdTakenError
        results = _resume(conversation, request)
        return self._run(agent, request, conversation, results)

    async def history(self, agent: PublishedAgent, conversation_id: str) -> list[ConversationEntry]:
        entries = await self._store.load_entries(conversation_id, scope=_scope(agent))
        if entries is None:
            raise ConversationNotFoundError
        return entries

    async def _run(
        self,
        agent: PublishedAgent,
        request: RunRequest,
        conversation: Conversation | None,
        results: DeferredToolResults | None,
    ) -> AsyncGenerator[NativeEvent]:
        carried = conversation.usage.requests if conversation is not None else 0
        with translate_model_errors():
            async with build_agent(
                self._model, self._tools, self._capabilities, agent, attended=request.attended
            ).run_stream_events(
                request.prompt,
                conversation=conversation,
                conversation_id=None if conversation is not None else request.conversation_id,
                run_id=request.run_id,
                deferred_tool_results=results,
                deps=request.run_work,
                timeout=RUN_SECONDS,
                usage_limits=UsageLimits(request_limit=carried + RUN_REQUESTS),
            ) as events:
                async for event in events:
                    if isinstance(event, AgentRunResultEvent):
                        await self._save(agent, event.result)
                        request.run_work.saved = True
                    yield event

    async def _save(self, agent: PublishedAgent, result: AgentRunResult[Any]) -> None:
        try:
            await self._store.save(result, scope=_scope(agent))
        except ConversationConflict as exc:
            raise ConversationChangedError from exc


def _scope(agent: PublishedAgent) -> str:
    return str(agent.id)


def _resume(conversation: Conversation | None, request: RunRequest) -> DeferredToolResults | None:
    open_calls = conversation.deferred_tool_requests if conversation is not None else None
    calls = [
        call
        for call in (open_calls.calls if open_calls is not None else [])
        if call.tool_name in INTERACTIONS
    ]
    if set(request.responses) - {call.tool_call_id for call in calls}:
        raise InvalidUserResponseError
    if not calls:
        return None
    try:
        return DeferredToolResults(
            calls={call.tool_call_id: _result(call, request) for call in calls}
        )
    except ValueError as exc:
        raise InvalidUserResponseError from exc


def _result(call: ToolCallPart, request: RunRequest) -> object:
    kind = INTERACTIONS[call.tool_name]
    if call.tool_call_id in request.responses:
        return kind.result(call, request.responses[call.tool_call_id])
    return kind.declined if request.prompt is None else kind.superseded
