"""The agent's tools against the real sandbox service."""

import os

import pytest
from asf_project_runtime.agents import service
from asf_project_runtime.sandboxes.opensandbox import OpenSandboxRunner
from asf_project_runtime.settings import SandboxServiceSettings
from conftest import scripted
from pydantic_ai.messages import ToolCallPart

NEEDED = ("ASF_SANDBOX_API_URL", "ASF_SANDBOX_API_KEY", "ASF_PROJECT_ID")

pytestmark = pytest.mark.skipif(
    not all(os.environ.get(name) for name in NEEDED),
    reason="export ASF_SANDBOX_API_URL, ASF_SANDBOX_API_KEY and ASF_PROJECT_ID",
)


def runner() -> OpenSandboxRunner:
    return OpenSandboxRunner(SandboxServiceSettings.model_validate({}))


async def test_the_agent_creates_runs_and_deletes_a_file() -> None:
    result = await service.ask(
        scripted(
            [
                ToolCallPart(
                    "write_file",
                    {"path": "app/greet.py", "content": 'print("from the sandbox: hello")\n'},
                    tool_call_id="w",
                ),
                ToolCallPart("shell", {"command": "python3 app/greet.py"}, tool_call_id="r"),
                ToolCallPart("shell", {"command": "rm app/greet.py"}, tool_call_id="d"),
                ToolCallPart("shell", {"command": "ls app"}, tool_call_id="l"),
            ],
            final="The file is gone.",
        ),
        service.AskTask(prompt="Create app/greet.py, run it, then delete it.", max_tokens=1024),
        runner=runner(),
        agents_path=None,
    )
    assert result.output == "The file is gone."
    assert result.sandbox_id
    assert len(result.tool_calls) == 4
    assert "from the sandbox: hello" in result.tool_calls[1].result
    assert "greet.py" not in result.tool_calls[3].result


async def test_the_agent_installs_and_uses_an_npm_package() -> None:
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
        service.AskTask(prompt="Install a small npm package and use it.", max_tokens=1024),
        runner=runner(),
        agents_path=None,
    )
    assert result.output == "The package works."
    assert len(result.tool_calls) == 3
    install = result.tool_calls[1]
    assert "added 1 package" in install.result or "up to date" in install.result
    assert result.tool_calls[2].result.splitlines()[0] == "number"
