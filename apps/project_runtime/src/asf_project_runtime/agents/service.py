import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import structlog
from asf_contracts.agents import PublishedAgent, load_agents
from asf_model_client import translate_model_errors
from pydantic_ai import Agent
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolReturnPart
from pydantic_ai.models import Model
from pydantic_ai.settings import ModelSettings

from asf_project_runtime.agents.errors import AgentNotFoundError, AgentRunTooLongError
from asf_project_runtime.sandboxes.base import SandboxRunner
from asf_project_runtime.tools import TOOL_SECONDS, agent_tools

log = structlog.stdlib.get_logger(__name__)

# The control plane forward closes a request after 300 seconds without response bytes, and the
# answer comes only once the run ends, so the run must end before that, with room to clean up.
RUN_SECONDS = 240
# Kept back from the run's own deadline for picking the sandbox before the run and closing it
# after, so the run gives its wrap-up answer before the outer budget cuts it.
RUN_MARGIN_SECONDS = 30
# Malformed shell arguments or an unknown tool name, more times in a row than this, end the whole
# run; the default allows one retry.
TOOL_RETRIES = 3
# Bounds the answer's size; only the answer's copy of each result is cut, not the agent's.
TOOL_RESULT_CHARS = 2_000
CUT_MARKER = "\n[...cut...]\n"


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
    args: str
    result: str


@dataclass(frozen=True)
class AskTask:
    prompt: str
    max_tokens: int
    agent_id: UUID | None = None
    sandbox_id: str | None = None


@dataclass(frozen=True)
class AskResult:
    output: str
    sandbox_id: str
    tool_calls: list[ToolCall]


async def ask(
    model: Model,
    task: AskTask,
    *,
    runner: SandboxRunner,
    agents_path: Path | None,
) -> AskResult:
    system_prompt: Sequence[str] = []
    if task.agent_id is not None:
        agent = next((a for a in read_agents(agents_path) if a.id == task.agent_id), None)
        if agent is None:
            raise AgentNotFoundError
        system_prompt = [agent.system_prompt]
    try:
        async with asyncio.timeout(RUN_SECONDS):
            async with runner.workspace(task.sandbox_id) as workspace:
                with translate_model_errors():
                    result = await Agent(
                        model,
                        system_prompt=system_prompt,
                        capabilities=agent_tools(),
                        retries={"tools": TOOL_RETRIES},
                        tool_timeout=TOOL_SECONDS,
                    ).run(
                        task.prompt,
                        workspace=workspace.backend,
                        model_settings=ModelSettings(max_tokens=task.max_tokens),
                        timeout=RUN_SECONDS - RUN_MARGIN_SECONDS,
                    )
    except (UsageLimitExceeded, TimeoutError) as exc:
        raise AgentRunTooLongError from exc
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
        part.tool_call_id: _cut(part.model_response_str())
        for message in messages
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    }
    return [
        ToolCall(
            name=call.tool_name,
            args=call.args_as_json_str(),
            result=results.get(call.tool_call_id, ""),
        )
        for message in messages
        if isinstance(message, ModelResponse)
        for call in message.tool_calls
    ]


def _cut(text: str) -> str:
    if len(text) <= TOOL_RESULT_CHARS:
        return text
    keep = TOOL_RESULT_CHARS - len(CUT_MARKER)
    head = keep // 2
    tail = text[len(text) - keep + head :]
    return f"{text[:head]}{CUT_MARKER}{tail}"
