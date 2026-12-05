"""A coding agent: PydanticAI's tool loop (think -> call a tool -> see the result -> repeat).

Tools come from `asf_tool_registry.TOOLS`: the model sees each request model's JSON schema
(field descriptions included) and every call runs in the sandbox through `SandboxClient`.
"""

from collections.abc import Callable
from typing import Any

from asf_sandbox_client import SandboxClient, SandboxError
from asf_tool_registry import TOOLS
from pydantic import BaseModel, ValidationError
from pydantic_ai import Agent, ModelRetry, Tool
from pydantic_ai.models import Model

SYSTEM_PROMPT = """\
You are a careful software engineer working in a repository at /workspace, inside a sandbox \
with no network. Use the tools to inspect files, edit them and run commands. All paths are \
relative to /workspace.

Work in small steps: look before you edit, write whole files with write_file, and run the \
tests to check your work. When the task is done (or impossible), reply with a short summary \
of what you changed and the final test result."""

# Called after every tool call: (tool name, request, result or error).
ToolObserver = Callable[[str, BaseModel, BaseModel | SandboxError], None]


def tool_schema(request_type: type[BaseModel]) -> dict[str, Any]:
    """The request model's JSON schema, minus `op` (set automatically, not the model's job)."""
    schema = request_type.model_json_schema()
    schema["properties"].pop("op", None)
    if "required" in schema:
        schema["required"] = [name for name in schema["required"] if name != "op"]
    return schema


class InvalidArgumentsError(ModelRetry):
    def __init__(self, tool: str, error: ValidationError) -> None:
        super().__init__(f"Invalid arguments for {tool}: {error}")


def make_tool(
    name: str, request_type: type[BaseModel], sandbox: SandboxClient, observe: ToolObserver
) -> Tool:
    def call(**arguments: object) -> dict[str, Any]:
        try:
            request = request_type.model_validate(arguments)
        except ValidationError as exc:
            raise InvalidArgumentsError(name, exc) from exc
        try:
            result = sandbox.execute(request)
        except SandboxError as exc:
            observe(name, request, exc)
            return {"error": exc.code, "message": exc.message}
        observe(name, request, result)
        return result.model_dump()

    return Tool.from_schema(
        call,
        name=name,
        description=request_type.__doc__ or name,
        json_schema=tool_schema(request_type),
    )


def build_agent(
    model: Model, sandbox: SandboxClient, observe: ToolObserver = lambda *_: None
) -> Agent[None, str]:
    tools = [
        make_tool(name, request_type, sandbox, observe)
        for name, (request_type, _result_type) in TOOLS.items()
    ]
    return Agent(model, instructions=SYSTEM_PROMPT, tools=tools)
