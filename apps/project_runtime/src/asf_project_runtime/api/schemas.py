from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from asf_project_runtime.sandboxes.base import MAX_OUTPUT

EXAMPLE_AGENT = {
    "id": "5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f",
    "agent_key": "greeting",
    "name": "greeting-1",
    "system_prompt": "You are the greeting agent of a software project.",
    "tools": [],
    "capabilities": ["chat"],
}


class HealthResponse(BaseModel):
    """A passing health check."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"status": "ok"}]})

    status: Literal["ok"] = Field(description="`ok`: the runtime is serving requests.")


class AskRequest(BaseModel):
    """A question for the project's default model."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{"prompt": "Reply with one word: pong", "max_tokens": 1024}]
        },
    )

    prompt: str = Field(
        min_length=1,
        max_length=4000,  # one question, not a conversation
        description="Text sent to the model.",
    )
    max_tokens: int = Field(
        default=1024,
        gt=0,
        le=4096,  # bounds what one call can generate on the shared gateway
        description="Generation limit. Reasoning models spend tokens thinking, so small "
        "values may leave none for the answer.",
    )
    agent_id: UUID | None = Field(
        default=None,
        description="One of the project's agents: the model answers with that agent's system "
        "prompt. Omitted: no system prompt.",
    )


class AskResponse(BaseModel):
    """The model's answer, and which gateway model gave it."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"output": "pong", "model_alias": "local-coder"}]}
    )

    output: str = Field(description="The model's answer.")
    model_alias: str = Field(description="Gateway alias of the model that answered.")


class ProjectAgent(BaseModel):
    """An agent added to the project."""

    model_config = ConfigDict(json_schema_extra={"examples": [EXAMPLE_AGENT]})

    id: UUID = Field(description="The agent's id in the project.")
    agent_key: str = Field(description="Key of the agent definition it is an instance of.")
    name: str = Field(description="Name unique within the project.")
    system_prompt: str = Field(description="Instructions the agent starts every task with.")
    tools: list[str] = Field(description="Names of the tools the agent may call.")
    capabilities: list[str] = Field(
        description="How users interact with it. `chat`: direct messages."
    )


class ProjectAgentList(BaseModel):
    """The agents the runtime serves."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"items": [EXAMPLE_AGENT]}]})

    items: list[ProjectAgent] = Field(description="Agents ordered by name.")


# Well below the control plane forward's read timeout, so the answer always gets through.
MAX_TIMEOUT_SECONDS = 240


class RunRequest(BaseModel):
    """A bash command to run in one of the project's sandboxes."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"command": "echo hello", "timeout_seconds": 60}]},
    )

    command: str = Field(min_length=1, max_length=10_000, description="Run with `bash -c`.")
    sandbox_id: str | None = Field(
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
    )


class RunResponse(BaseModel):
    """How the command ended and what it printed."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "sandbox_id": "6cbe5d2f-18e0-432d-acc5-78a844597e39",
                    "timed_out": False,
                    "exit_code": 0,
                    "stdout": "hello\n",
                    "stderr": "",
                }
            ]
        }
    )

    sandbox_id: str = Field(description="Id of the sandbox it ran in.")
    timed_out: bool = Field(description="Whether it was stopped at its timeout.")
    exit_code: int | None = Field(description="The command's exit code; null when it timed out.")
    stdout: str = Field(
        description=f"Standard output, cut after {MAX_OUTPUT} characters; what it printed "
        "before its timeout when it timed out."
    )
    stderr: str = Field(
        description=f"Standard error, cut after {MAX_OUTPUT} characters; what it printed "
        "before its timeout when it timed out."
    )
