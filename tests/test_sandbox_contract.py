"""The harness's rules for a sandbox-service workspace, checked against the real sandbox service.

The whole module skips unless the developer exports the sandbox service's address, its key and
the project id in the environment.
"""

import os
from collections.abc import AsyncIterator
from typing import ClassVar

import pytest
from asf_project_runtime.agents import service
from asf_project_runtime.sandboxes.opensandbox import OpenSandboxRunner
from asf_project_runtime.settings import SandboxServiceSettings
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.workspaces import WorkspaceBackend
from pydantic_ai.workspaces.conformance import WorkspaceBackendSuite

NEEDED = ("ASF_SANDBOX_API_URL", "ASF_SANDBOX_API_KEY", "ASF_PROJECT_ID")

pytestmark = pytest.mark.skipif(
    not all(os.environ.get(name) for name in NEEDED),
    reason="export ASF_SANDBOX_API_URL, ASF_SANDBOX_API_KEY and ASF_PROJECT_ID",
)


def settings() -> SandboxServiceSettings:
    return SandboxServiceSettings.model_validate({})


def runner() -> OpenSandboxRunner:
    return OpenSandboxRunner(settings())


class TestSandboxServiceWorkspace(WorkspaceBackendSuite):
    """Every rule the backend contract states, on a sandbox attached by the runtime."""

    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [
        pytest.mark.anyio,
        pytest.mark.skipif(
            not all(os.environ.get(name) for name in NEEDED),
            reason="export ASF_SANDBOX_API_URL, ASF_SANDBOX_API_KEY and ASF_PROJECT_ID",
        ),
    ]

    @pytest.fixture
    async def backend(self) -> AsyncIterator[WorkspaceBackend]:
        async with runner().workspace(None) as workspace:
            yield workspace.backend


def scripted(steps: list[ToolCallPart | TextPart], final: str = "done") -> FunctionModel:
    """A model that replays `steps` one tool call at a time, then answers."""

    def fn(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        made = [
            part for message in messages for part in message.parts if isinstance(part, ToolCallPart)
        ]
        if len(made) < len(steps):
            return ModelResponse(parts=[steps[len(made)]])
        return ModelResponse(parts=[TextPart(final)])

    return FunctionModel(fn, model_name="local-coder")


APP = 'print("from the sandbox: hello")\n'


class TestAskInARealSandbox:
    async def test_the_agent_creates_runs_reads_and_deletes_a_file(self) -> None:
        result = await service.ask(
            scripted(
                [
                    ToolCallPart(
                        "write_file",
                        {"path": "app/greet.py", "content": APP},
                        tool_call_id="w",
                    ),
                    ToolCallPart("shell", {"command": "python3 app/greet.py"}, tool_call_id="r"),
                    ToolCallPart("shell", {"command": "rm app/greet.py"}, tool_call_id="d"),
                    ToolCallPart("shell", {"command": "ls app"}, tool_call_id="l"),
                ],
                final="The file is gone.",
            ),
            service.AskTask(prompt="Create app/greet.py, run it, then delete it."),
            sandboxes=runner(),
            agents_path=None,
        )
        assert result.output == "The file is gone."
        assert len(result.tool_calls) == 4
        assert "from the sandbox: hello" in result.tool_calls[1].result
        assert result.sandbox_id

    async def test_the_agent_installs_and_uses_an_npm_package(self) -> None:
        ready = await runner().run(None, "command -v npm", 30)
        if ready.exit_code != 0:
            pytest.skip("the sandbox image has no npm")
        result = await service.ask(
            scripted(
                [
                    ToolCallPart("shell", {"command": "npm init -y"}, tool_call_id="i"),
                    ToolCallPart("shell", {"command": "npm install ms@2.1.3"}, tool_call_id="n"),
                    ToolCallPart(
                        "shell",
                        {"command": "node -e \"console.log(typeof require('ms')('5 min'))\""},
                        tool_call_id="u",
                    ),
                ],
                final="The package works.",
            ),
            service.AskTask(prompt="Install a small npm package and use it."),
            sandboxes=runner(),
            agents_path=None,
        )
        assert result.output == "The package works."
        assert len(result.tool_calls) == 3
