from pathlib import Path
from typing import get_args

import pytest
from asf_contracts.agents import PublishedAgent
from asf_contracts.skills import SkillName
from asf_control_plane.agents.service import CATALOG
from asf_project_runtime.capabilities.catalog import project_capabilities
from asf_project_runtime.engine.engine import build_agent
from asf_project_runtime.skills.skill_library import DEFINITIONS_DIR
from asf_project_runtime.tools.catalog import project_tools
from conftest import FakeSandboxRunner, replying
from pydantic_ai.messages import ModelMessage, ToolCallPart, UserPromptPart
from pydantic_ai.models.function import AgentInfo

LOAD = "load_capability"
SKILLS = get_args(SkillName)
VERIFY: SkillName = "verify-change"


def developer(skills: list[str]) -> PublishedAgent:
    return PublishedAgent.model_validate(
        {
            "id": "5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f",
            "agent_key": "developer",
            "name": "developer-1",
            "system_prompt": "Do what you are asked.",
            "tools": [],
            "capabilities": [],
            "skills": skills,
            "permission_policy": "code",
        }
    )


async def first_request(tmp_path: Path, skills: list[str]) -> AgentInfo:
    seen: list[AgentInfo] = []

    def reply(_messages: list[ModelMessage], info: AgentInfo) -> str:
        seen.append(info)
        return "Done."

    registry = project_capabilities(FakeSandboxRunner(tmp_path))
    await build_agent(replying(reply), project_tools(), registry, developer(skills)).run("Go.")
    return seen[0]


def test_the_runtime_ships_exactly_the_skills_the_contract_names() -> None:
    shipped = {path.parent.name for path in DEFINITIONS_DIR.glob("*/SKILL.md")}
    assert shipped == set(get_args(SkillName))
    assert {path.name for path in DEFINITIONS_DIR.iterdir() if path.is_dir()} == shipped


async def test_every_shipped_skill_is_offered_by_name(tmp_path: Path) -> None:
    info = await first_request(tmp_path, list(get_args(SkillName)))
    assert info.instructions is not None
    for name in get_args(SkillName):
        assert name in info.instructions
    assert LOAD in {tool.name for tool in info.function_tools}


async def test_an_agent_without_skills_is_offered_none(tmp_path: Path) -> None:
    info = await first_request(tmp_path, [])
    assert LOAD not in {tool.name for tool in info.function_tools}
    assert VERIFY not in (info.instructions or "")


async def test_an_agent_is_offered_only_its_own_skills(tmp_path: Path) -> None:
    info = await first_request(tmp_path, [VERIFY])
    assert info.instructions is not None
    offered = {name for name in get_args(SkillName) if name in info.instructions}
    assert offered == {VERIFY}


async def test_a_loaded_skill_reaches_the_model(tmp_path: Path) -> None:
    requests: list[list[ModelMessage]] = []

    def reply(messages: list[ModelMessage], _info: AgentInfo) -> str | ToolCallPart:
        requests.append(messages)
        if len(messages) == 1:
            return ToolCallPart(LOAD, {"id": VERIFY})
        return "Done."

    registry = project_capabilities(FakeSandboxRunner(tmp_path))
    agent = developer([VERIFY])
    await build_agent(replying(reply), project_tools(), registry, agent).run("Go.")
    body = (DEFINITIONS_DIR / VERIFY / "SKILL.md").read_text().split("---\n", 2)[2]
    before, after = (
        "".join(
            str(part.content)
            for message in messages
            for part in message.parts
            if isinstance(part, UserPromptPart)
        )
        for messages in requests
    )
    assert body.strip() not in before
    assert body.strip() in after


def named_skills(text: str) -> set[str]:
    return {name for name in SKILLS if f"`{name}`" in text}


@pytest.mark.parametrize("key", sorted(CATALOG))
def test_a_definition_names_exactly_its_skills_and_they_only_its_own(key: str) -> None:
    definition = CATALOG[key]
    assert named_skills(definition.system_prompt) == set(definition.skills)
    for skill in definition.skills:
        assert named_skills((DEFINITIONS_DIR / skill / "SKILL.md").read_text()) <= {
            *definition.skills
        }
