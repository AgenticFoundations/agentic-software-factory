from datetime import datetime, timedelta
from typing import Any

import pytest
from asf_contracts.agents import ToolOverride
from asf_project_runtime.tools.catalog import project_tools
from asf_project_runtime.tools.tool_registry import ToolRegistry
from conftest import replying, scripted
from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessage, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import AgentInfo
from pydantic_ai.toolsets import AbstractToolset, FunctionToolset


def greet() -> str:
    """Says hello."""
    return "hello"


def wave() -> str:
    """Waves."""
    return "waving"


def registry() -> ToolRegistry:
    tools = ToolRegistry()
    tools.register("greet", lambda: FunctionToolset([greet]))
    tools.register("wave", lambda: FunctionToolset([wave]))
    return tools


async def described(toolset: AbstractToolset[Any]) -> dict[str, str | None]:
    seen: dict[str, str | None] = {}

    def reply(_messages: list[ModelMessage], info: AgentInfo) -> str:
        seen.update({tool.name: tool.description for tool in info.function_tools})
        return "Done."

    await Agent(replying(reply), toolsets=[toolset]).run("Go.")
    return seen


async def offered(toolset: AbstractToolset[Any]) -> list[str]:
    return sorted(await described(toolset))


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        pytest.param(["greet"], ["greet"], id="one"),
        pytest.param(["greet", "wave"], ["greet", "wave"], id="from-two-entries"),
        pytest.param(["greet", "greet"], ["greet"], id="listed-twice"),
    ],
)
async def test_only_the_tools_asked_for_reach_the_model(
    names: list[str], expected: list[str]
) -> None:
    assert await offered(registry().resolve(names)) == expected


@pytest.mark.parametrize(
    ("override", "expected"),
    [
        pytest.param(ToolOverride(name="say_hello"), {"say_hello": "Says hello."}, id="name"),
        pytest.param(ToolOverride(description="Greets."), {"greet": "Greets."}, id="description"),
        pytest.param(
            ToolOverride(name="say_hello", description="Greets."),
            {"say_hello": "Greets."},
            id="both",
        ),
    ],
)
async def test_an_override_reaches_the_model(
    override: ToolOverride, expected: dict[str, str | None]
) -> None:
    toolset = registry().resolve(["greet", "wave"], {"greet": override})
    assert await described(toolset) == expected | {"wave": "Waves."}


async def test_a_renamed_tool_still_runs() -> None:
    toolset = registry().resolve(["greet"], {"greet": ToolOverride(name="say_hello")})
    model = scripted([ToolCallPart("say_hello", {}, tool_call_id="g")], "Done.")
    result = await Agent(model, toolsets=[toolset]).run("Go.")
    [returned] = [
        part
        for message in result.all_messages()
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    ]
    assert returned.content == "hello"


def test_a_name_registered_twice_is_refused() -> None:
    tools = registry()
    with pytest.raises(ValueError, match="'greet'"):
        tools.register("greet", lambda: FunctionToolset([greet]))


def test_an_unknown_name_is_refused() -> None:
    with pytest.raises(ValueError, match="'missing'"):
        registry().resolve(["greet", "missing"])


async def test_the_current_time_tool_answers_in_utc() -> None:
    model = scripted([ToolCallPart("get_current_time", {}, tool_call_id="t")], "Done.")
    result = await Agent(model, toolsets=[project_tools().resolve(["get_current_time"])]).run(
        "What time is it?"
    )
    [returned] = [
        part
        for message in result.all_messages()
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    ]
    assert datetime.fromisoformat(str(returned.content)).utcoffset() == timedelta(0)
