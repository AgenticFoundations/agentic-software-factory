from pathlib import Path
from typing import get_args

import pytest
from asf_contracts.agents import PublishedAgent
from asf_contracts.capabilities import CapabilityName
from asf_contracts.tools import ToolName
from asf_project_runtime.capabilities.capability_registry import CapabilityRegistry
from asf_project_runtime.capabilities.catalog import project_capabilities
from asf_project_runtime.capabilities.chat_capability import ChatCapability
from asf_project_runtime.capabilities.code_read_capability import CodeReadCapability
from asf_project_runtime.capabilities.code_write_capability import CodeWriteCapability
from asf_project_runtime.engine.engine import build_agent
from asf_project_runtime.tools.catalog import project_tools
from conftest import FakeSandboxRunner, replying
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo

READ = ["grep", "list_files", "read_file"]
WRITE = sorted([*READ, "edit_file", "shell", "write_file"])


async def seen_by_model(
    tmp_path: Path,
    capabilities: list[str],
    tools: list[str],
    tool_overrides: dict[str, dict[str, str]] | None = None,
) -> AgentInfo:
    seen: list[AgentInfo] = []

    def reply(_messages: list[ModelMessage], info: AgentInfo) -> str:
        seen.append(info)
        return "Done."

    agent = PublishedAgent.model_validate(
        {
            "id": "5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f",
            "agent_key": "developer",
            "name": "developer-1",
            "system_prompt": "Do what you are asked.",
            "tools": tools,
            "tool_overrides": tool_overrides or {},
            "capabilities": capabilities,
            "skills": [],
            "permission_policy": "code",
        }
    )
    registry = project_capabilities(FakeSandboxRunner(tmp_path))
    await build_agent(replying(reply), project_tools(), registry, agent).run("Go.")
    return seen[-1]


async def offered(tmp_path: Path, capabilities: list[str], tools: list[str]) -> list[str]:
    info = await seen_by_model(tmp_path, capabilities, tools)
    return sorted(tool.name for tool in info.function_tools)


@pytest.mark.parametrize(
    ("capabilities", "tools", "expected"),
    [
        pytest.param(["chat"], [], ["ask_user_question"], id="chat"),
        pytest.param(["code_read"], [], READ, id="code-read-cannot-write"),
        pytest.param(["code_write"], [], WRITE, id="code-write"),
        pytest.param(["chat", "chat"], [], ["ask_user_question"], id="listed-twice"),
        pytest.param([], ["get_current_time"], ["get_current_time"], id="tool-alone"),
        pytest.param(
            ["chat", "code_write"],
            ["get_current_time"],
            sorted(["ask_user_question", "get_current_time", *WRITE]),
            id="all",
        ),
    ],
)
async def test_only_the_definitions_capabilities_and_tools_reach_the_model(
    tmp_path: Path, capabilities: list[str], tools: list[str], expected: list[str]
) -> None:
    assert await offered(tmp_path, capabilities, tools) == expected


@pytest.mark.parametrize(
    ("capability", "name"),
    [
        pytest.param(ChatCapability, "chat", id="chat"),
        pytest.param(CodeReadCapability, "code_read", id="code-read"),
        pytest.param(CodeWriteCapability, "code_write", id="code-write"),
    ],
)
async def test_a_capability_names_the_tools_it_brings(
    tmp_path: Path,
    capability: type[ChatCapability | CodeReadCapability | CodeWriteCapability],
    name: str,
) -> None:
    assert sorted(capability.TOOL_NAMES) == await offered(tmp_path, [name], [])


async def test_a_definitions_override_reaches_the_model(tmp_path: Path) -> None:
    override = {"name": "current_time", "description": "Today's date and time."}
    info = await seen_by_model(tmp_path, [], ["get_current_time"], {"get_current_time": override})
    [tool] = info.function_tools
    assert (tool.name, tool.description) == (override["name"], override["description"])


def test_every_name_the_contract_allows_is_registered(tmp_path: Path) -> None:
    capability_names = get_args(CapabilityName)
    registry = project_capabilities(FakeSandboxRunner(tmp_path))
    assert len(registry.resolve(capability_names)) == len(capability_names)
    project_tools().resolve(get_args(ToolName))


def test_a_name_registered_twice_is_refused() -> None:
    registry = CapabilityRegistry()
    registry.register("chat", ChatCapability)
    with pytest.raises(ValueError, match="'chat'"):
        registry.register("chat", ChatCapability)


def test_an_unknown_name_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="'missing'"):
        project_capabilities(FakeSandboxRunner(tmp_path)).resolve(["chat", "missing"])
