from typing import Annotated, Literal
from uuid import UUID

from asf_http.api import RequestModel
from pydantic import BaseModel, Field

from asf_project_runtime.agents.service import TOOL_RESULT_CHARS
from asf_project_runtime.sandboxes.base import MAX_OUTPUT

AgentId = Annotated[UUID, Field(examples=["5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f"])]
SandboxId = Annotated[str, Field(examples=["6cbe5d2f-18e0-432d-acc5-78a844597e39"])]


class HealthResponse(BaseModel):
    """A passing health check."""

    status: Literal["ok"] = Field(
        description="`ok`: the runtime is serving requests.", examples=["ok"]
    )


class AskRequest(RequestModel):
    """A task for the project's agent, running in one of the project's sandboxes."""

    prompt: str = Field(
        min_length=1,
        max_length=4000,  # one task, not a conversation
        description="Text the agent works on.",
        examples=["Write hello.py that prints hi, run it and report the output."],
    )
    max_tokens: int = Field(
        default=4096,
        gt=0,
        le=4096,  # bounds what each response can generate on the shared gateway
        description="Generation limit per model response. A response that runs out while the "
        "agent writes a tool call, such as a whole file, fails the whole request. Reasoning "
        "models spend tokens thinking, so small values may leave none for the answer.",
        examples=[4096],
    )
    agent_id: AgentId | None = Field(
        default=None,
        description="One of the project's agents: the model works with that agent's system "
        "prompt on top of its coding guidance; the agent's tools and permission policy don't "
        "apply. Omitted: coding guidance only.",
    )
    sandbox_id: SandboxId | None = Field(
        default=None,
        max_length=64,
        description="Id of the sandbox the agent works in, as listed for the project. Omitted: "
        "the project's oldest ready sandbox.",
    )


class ToolCall(BaseModel):
    """One tool the agent called and what it got back."""

    name: str = Field(description="Name of the tool called.", examples=["write_file"])
    args: str = Field(
        description="The tool's arguments as JSON text, never cut.",
        examples=['{"path":"hello.py","content":"print(\'hi\')\\n"}'],
    )
    result: str = Field(
        description=f"What the tool returned, cut after {TOOL_RESULT_CHARS} characters, keeping "
        "both ends; the error text the model saw when the call failed, or empty when the call "
        "got no result.",
        examples=["Wrote 12 chars (1 lines) to hello.py."],
    )


class AskResponse(BaseModel):
    """What the agent answered, where it worked, and the tools it called."""

    output: str = Field(
        description="The agent's final answer; when time runs short, a wrap-up saying what "
        "is left unfinished.",
        examples=["hello.py is written, ran and printed hi."],
    )
    model_alias: str = Field(
        description="Gateway alias of the model that answered.", examples=["local-coder"]
    )
    sandbox_id: SandboxId = Field(
        description="Id of the sandbox the agent worked in.",
    )
    tool_calls: list[ToolCall] = Field(
        description="The tools the agent called, in the order it called them.",
    )


class ProjectAgent(BaseModel):
    """An agent added to the project."""

    id: AgentId = Field(description="The agent's id in the project.")
    agent_key: str = Field(
        description="Key of the agent definition it is an instance of.", examples=["greeting"]
    )
    name: str = Field(description="Name unique within the project.", examples=["greeting-1"])
    system_prompt: str = Field(
        description="Instructions the agent starts every task with.",
        examples=["You are the greeting agent of a software project."],
    )
    tools: list[str] = Field(description="Names of the tools the agent may call.", examples=[[]])
    capabilities: list[str] = Field(
        description="How users interact with it. `chat`: direct messages.", examples=[["chat"]]
    )


class ProjectAgentList(BaseModel):
    """The agents the runtime serves."""

    items: list[ProjectAgent] = Field(description="Agents ordered by name.")


# Well below the control plane forward's read timeout, so the answer always gets through.
MAX_TIMEOUT_SECONDS = 240


class RunRequest(RequestModel):
    """A bash command to run in one of the project's sandboxes."""

    command: str = Field(
        min_length=1, max_length=10_000, description="Run with `bash -c`.", examples=["echo hello"]
    )
    sandbox_id: SandboxId | None = Field(
        default=None,
        max_length=64,
        description="Id of the sandbox to run it in, as listed for the project. Omitted: the "
        "project's oldest ready sandbox.",
    )
    timeout_seconds: int = Field(
        default=60,
        ge=1,
        le=MAX_TIMEOUT_SECONDS,
        description="The command and everything it started are stopped after this long.",
        examples=[60],
    )


class RunResponse(BaseModel):
    """How the command ended and what it printed."""

    sandbox_id: SandboxId = Field(description="Id of the sandbox it ran in.")
    timed_out: bool = Field(description="Whether it was stopped at its timeout.", examples=[False])
    exit_code: int | None = Field(
        description="The command's exit code; null when it timed out.", examples=[0]
    )
    stdout: str = Field(
        description=f"Standard output, cut after {MAX_OUTPUT} characters; what it printed "
        "before its timeout when it timed out.",
        examples=["hello\n"],
    )
    stderr: str = Field(
        description=f"Standard error, cut after {MAX_OUTPUT} characters; what it printed "
        "before its timeout when it timed out.",
        examples=[""],
    )
