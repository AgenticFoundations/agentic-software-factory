import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import structlog
from asf_contracts.agents import PublishedAgent, load_agents
from asf_model_client import translate_model_errors
from pydantic_ai import Agent, UsageLimits
from pydantic_ai.messages import ModelMessage, ToolCallPart, ToolReturnPart
from pydantic_ai.models import Model
from pydantic_ai.settings import ModelSettings
from pydantic_ai.workspaces import WorkspaceUnavailableError

from asf_project_runtime.agents.errors import AgentNotFoundError, AgentRunTimedOutError
from asf_project_runtime.sandboxes.base import SandboxRunner
from asf_project_runtime.sandboxes.errors import SandboxNotReadyError
from asf_project_runtime.tools import agent_tools

log = structlog.stdlib.get_logger(__name__)

# The control plane forward closes a request after 300 seconds without response bytes, and this
# route answers only when the run ends, so the run must end before that.
RUN_SECONDS = 270
REQUEST_LIMIT = 50
TOOL_RESULT_CHARS = 2_000


def read_agents(path: Path | None) -> list[PublishedAgent]:
    # Read on every call: the file changes in place when agents are added or removed.
    if path is None:
        return []
    agents, refused = load_agents(path.read_text(encoding="utf-8"))
    for agent in refused:
        log.warning(
            "agent_refused",
            log_id="d41f8a",
            agent_id=agent.id,
            permission_policy=agent.permission_policy,
        )
    return agents


@dataclass(frozen=True)
class ToolCall:
    name: str
    args: str  # the arguments as the model sent them, JSON text
    result: str


@dataclass(frozen=True)
class AskTask:
    prompt: str
    agent_id: UUID | None = None
    sandbox_id: str | None = None
    max_tokens: int = 1024


@dataclass(frozen=True)
class AskResult:
    output: str
    sandbox_id: str
    tool_calls: list[ToolCall]


async def ask(
    model: Model,
    task: AskTask,
    *,
    sandboxes: SandboxRunner,
    agents_path: Path | None,
) -> AskResult:
    system_prompt: Sequence[str] = []
    if task.agent_id is not None:
        agent = next((a for a in read_agents(agents_path) if a.id == task.agent_id), None)
        if agent is None:
            raise AgentNotFoundError
        system_prompt = [agent.system_prompt]
    try:
        # One budget covers the workspace pick and the run together.
        async with asyncio.timeout(RUN_SECONDS):
            async with sandboxes.workspace(task.sandbox_id) as workspace:
                try:
                    with translate_model_errors():
                        result = await Agent(
                            model, system_prompt=system_prompt, capabilities=agent_tools()
                        ).run(
                            task.prompt,
                            workspace=workspace.backend,
                            model_settings=ModelSettings(max_tokens=task.max_tokens),
                            usage_limits=UsageLimits(request_limit=REQUEST_LIMIT),
                        )
                except WorkspaceUnavailableError as exc:
                    # The sandbox went away while the run was using it.
                    raise SandboxNotReadyError from exc
    except TimeoutError as exc:
        raise AgentRunTimedOutError from exc
    calls = _tool_calls(result.all_messages())
    log.info(
        "agent_asked",
        log_id="3d8e21",
        sandbox_id=workspace.sandbox_id,
        tool_calls=len(calls),
    )
    return AskResult(
        output=result.output,
        sandbox_id=workspace.sandbox_id,
        tool_calls=calls,
    )


def _tool_calls(messages: list[ModelMessage]) -> list[ToolCall]:
    results = {
        part.tool_call_id: str(part.content)[:TOOL_RESULT_CHARS]
        for message in messages
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    }
    return [
        ToolCall(
            name=part.tool_name,
            args=part.args_as_json_str(),
            result=results.get(part.tool_call_id, ""),
        )
        for message in messages
        for part in message.parts
        if isinstance(part, ToolCallPart)
    ]
