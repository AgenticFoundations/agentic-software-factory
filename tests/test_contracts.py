from uuid import uuid4

import yaml
from asf_contracts.agents import PublishedAgent, dump_agents, load_agents
from asf_contracts.policies import PermissionPolicy, dump_policies, load_policies
from pydantic import BaseModel, ConfigDict


class HarnessV02Agent(BaseModel):
    """The published-agent contract harness v0.2 runtimes read."""

    model_config = ConfigDict(frozen=True)

    id: str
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
    assert load_agents(dump_agents([agent])) == [agent]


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
    assert load_agents(dumped) == [agent]


def test_an_empty_file_has_no_agents() -> None:
    assert load_agents("") == []
    assert load_agents(dump_agents([])) == []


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
        id=str(agent.id),
        agent_key="developer",
        name="developer-1",
        system_prompt="Implement one issue.",
        tools=(),
        capabilities=(),
    )


def test_the_policy_is_published() -> None:
    agent = PublishedAgent(
        id=uuid4(),
        agent_key="developer",
        name="developer-1",
        system_prompt="Implement one issue.",
        tools=(),
        capabilities=(),
        permission_policy="code",
    )
    dumped = yaml.safe_load(dump_agents([agent]))[0]
    assert dumped["permission_policy"] == "code"
    assert load_agents(dump_agents([agent])) == [agent]


def test_policies_round_trip_through_yaml() -> None:
    policies = [
        PermissionPolicy(name="read_only", description="Reads files and fetches branches."),
        PermissionPolicy(name="code", description="Also edits code and pushes."),
    ]
    assert load_policies(dump_policies(policies)) == policies


def test_an_empty_policy_file_has_no_policies() -> None:
    assert load_policies("") == []
    assert load_policies(dump_policies([])) == []
