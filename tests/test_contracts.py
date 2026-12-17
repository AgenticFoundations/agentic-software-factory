from uuid import UUID, uuid4

import pytest
import yaml
from asf_contracts.agents import PublishedAgent, RefusedAgent, dump_agents, load_agents
from asf_contracts.policies import (
    PermissionPolicy,
    dump_policies,
    load_policies,
    load_policy_catalog,
)
from pydantic import BaseModel, ConfigDict, ValidationError


class HarnessV02Agent(BaseModel):
    """The published-agent contract harness v0.2 runtimes read."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    agent_key: str
    name: str
    system_prompt: str
    tools: tuple[str, ...]
    capabilities: tuple[str, ...]


def test_published_agents_round_trip_through_yaml() -> None:
    agent = PublishedAgent(
        id=uuid4(),
        agent_key="chat",
        name="chat-1",
        system_prompt="Multi-line\nprompt: with a colon.",
        tools=(),
        capabilities=("chat",),
        permission_policy="read_only",
    )
    assert load_agents(dump_agents([agent])) == ([agent], [])


def test_non_ascii_agents_round_trip() -> None:
    agent = PublishedAgent(
        id=uuid4(),
        agent_key="greeting",
        name="greeting-1",
        system_prompt="Start every reply with the 👋 emoji.",
        tools=(),
        capabilities=("chat",),
        permission_policy="read_only",
    )
    dumped = dump_agents([agent])
    assert dumped.isascii()
    assert load_agents(dumped) == ([agent], [])


def test_an_empty_file_has_no_agents() -> None:
    assert load_agents("") == ([], [])
    assert load_agents(dump_agents([])) == ([], [])


def test_a_v02_runtime_still_reads_a_published_agent() -> None:
    agent = PublishedAgent(
        id=uuid4(),
        agent_key="developer",
        name="developer-1",
        system_prompt="Implement one issue.",
        tools=(),
        capabilities=(),
        permission_policy="code",
    )
    parsed = HarnessV02Agent.model_validate(yaml.safe_load(dump_agents([agent]))[0])
    assert parsed == HarnessV02Agent(
        id=agent.id,
        agent_key="developer",
        name="developer-1",
        system_prompt="Implement one issue.",
        tools=(),
        capabilities=(),
    )


def test_an_unknown_policy_refuses_only_that_agent() -> None:
    known = PublishedAgent(
        id=uuid4(),
        agent_key="developer",
        name="developer-1",
        system_prompt="Implement one issue.",
        tools=(),
        capabilities=(),
        permission_policy="code",
    )
    unknown_id = str(uuid4())
    items = yaml.safe_load(dump_agents([known]))
    items.append(
        {
            "id": unknown_id,
            "agent_key": "reviewer",
            "name": "reviewer-1",
            "system_prompt": "Review the change.",
            "tools": [],
            "capabilities": [],
            "permission_policy": "reviewer",
        }
    )
    loaded, refused = load_agents(yaml.safe_dump(items))
    assert loaded == [known]
    assert refused == [RefusedAgent(id=unknown_id, permission_policy="reviewer")]


def test_a_bad_field_other_than_the_policy_still_raises() -> None:
    agent = PublishedAgent(
        id=uuid4(),
        agent_key="developer",
        name="developer-1",
        system_prompt="Implement one issue.",
        tools=(),
        capabilities=(),
        permission_policy="code",
    )
    items = yaml.safe_load(dump_agents([agent]))
    items[0]["id"] = "not-a-uuid"
    with pytest.raises(ValidationError, match="id"):
        load_agents(yaml.safe_dump(items))


@pytest.mark.parametrize(
    ("body", "message"),
    [
        pytest.param("", "empty", id="empty"),
        pytest.param(
            "- name: read_only\n  description: Reads files.\n"
            "- name: read_only\n  description: Reads more.\n",
            "repeats names",
            id="duplicate-name",
        ),
    ],
)
def test_a_bad_policy_catalog_is_refused(body: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        load_policy_catalog(body)


def test_a_policy_description_with_an_astral_character_survives_yaml() -> None:
    policies = [PermissionPolicy(name="read_only", description="Reads files 🙂.")]
    dumped = dump_policies(policies)
    assert dumped.isascii()
    assert load_policies(dumped) == policies


def test_an_empty_policy_file_has_no_policies() -> None:
    assert load_policies("") == []
    assert load_policies(dump_policies([])) == []
