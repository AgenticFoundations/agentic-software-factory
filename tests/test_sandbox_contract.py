import os
from pathlib import Path

import pytest
from asf_contracts.agents import PublishedAgent
from asf_project_runtime.engine.engine import build_agent
from asf_project_runtime.run_work import RunWork
from asf_project_runtime.sandboxes.opensandbox import OpenSandboxRunner
from asf_project_runtime.settings import SandboxServiceSettings
from conftest import fake_capabilities, scripted, tool_registry
from pydantic_ai.messages import ToolCallPart, ToolReturnPart

NEEDED = ("ASF_SANDBOX_API_URL", "ASF_SANDBOX_API_KEY", "ASF_PROJECT_ID")

pytestmark = pytest.mark.skipif(
    not all(os.environ.get(name) for name in NEEDED),
    reason="export ASF_SANDBOX_API_URL, ASF_SANDBOX_API_KEY and ASF_PROJECT_ID",
)

CODER = PublishedAgent.model_validate(
    {
        "id": "6a2e9d4c-1b7f-4a3e-9c5d-8e0f2b6a4d1c",
        "agent_key": "developer",
        "name": "developer-1",
        "system_prompt": "Do what you are asked.",
        "tools": [],
        "capabilities": ["code_write"],
        "skills": [],
        "permission_policy": "code",
    }
)


async def tool_results(tmp_path: Path, steps: list[ToolCallPart]) -> list[str]:
    capabilities = fake_capabilities(
        tmp_path, OpenSandboxRunner(SandboxServiceSettings.model_validate({}))
    )
    agent = build_agent(scripted(steps, "Done."), tool_registry(), capabilities, CODER)
    result = await agent.run("Go.", deps=RunWork())
    assert result.output == "Done."
    return [
        str(part.content)
        for message in result.all_messages()
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    ]


def shell(command: str, call_id: str) -> ToolCallPart:
    return ToolCallPart("shell", {"command": command}, tool_call_id=call_id)


async def test_the_agent_creates_runs_and_deletes_a_file(tmp_path: Path) -> None:
    write = ToolCallPart(
        "write_file",
        {"path": "app/greet.py", "content": 'print("from the sandbox: hello")\n'},
        tool_call_id="w",
    )
    results = await tool_results(
        tmp_path,
        [
            write,
            shell("python3 app/greet.py", "r"),
            shell("rm app/greet.py", "d"),
            shell("ls app", "l"),
        ],
    )
    assert len(results) == 4
    assert "from the sandbox: hello" in results[1]
    assert "greet.py" not in results[3]


async def test_the_agent_installs_and_uses_an_npm_package(tmp_path: Path) -> None:
    [npm] = await tool_results(tmp_path, [shell("command -v npm || echo missing", "c")])
    if "missing" in npm:
        pytest.skip("the sandbox image has no npm")
    results = await tool_results(
        tmp_path,
        [
            shell("npm init -y", "i"),
            shell("npm install ms@2.1.3", "n"),
            shell("node -e \"console.log(typeof require('ms')('5 min'))\"", "u"),
        ],
    )
    assert "added 1 package" in results[1] or "up to date" in results[1]
    assert results[2].splitlines()[0] == "number"
