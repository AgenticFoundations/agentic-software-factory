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
from asf_contracts.project import (
    ProjectSettings,
    dump_project_settings,
    load_project_settings,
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


def agent(**overrides: object) -> PublishedAgent:
    return PublishedAgent.model_validate(
        {
            "id": uuid4(),
            "agent_key": "developer",
            "name": "developer-1",
            "system_prompt": "Implement one issue.",
            "tools": (),
            "capabilities": (),
            "skills": (),
            "permission_policy": "code",
            **overrides,
        }
    )


def test_published_agents_round_trip_through_yaml() -> None:
    published = agent(
        system_prompt="Multi-line\nprompt: with a colon.",
        tools=("get_current_time",),
        tool_overrides={"get_current_time": {"name": "now", "description": "The time."}},
    )
    assert load_agents(dump_agents([published])) == ([published], [])


def test_non_ascii_agents_round_trip() -> None:
    published = agent(system_prompt="Start every reply with the 👋 emoji.")
    dumped = dump_agents([published])
    assert dumped.isascii()
    assert load_agents(dumped) == ([published], [])


def test_an_empty_file_has_no_agents() -> None:
    assert load_agents("") == ([], [])
    assert load_agents(dump_agents([])) == ([], [])


def test_a_v02_runtime_still_reads_a_published_agent() -> None:
    published = agent()
    parsed = HarnessV02Agent.model_validate(yaml.safe_load(dump_agents([published]))[0])
    assert parsed == HarnessV02Agent(**published.model_dump(exclude={"permission_policy"}))


@pytest.mark.parametrize(
    ("fields", "unknown"),
    [
        pytest.param({"permission_policy": "reviewer"}, ("reviewer",), id="unknown policy"),
        pytest.param({"tools": ["get_current_time", "deploy"]}, ("deploy",), id="unknown tool"),
        pytest.param({"capabilities": ["chat", "review"]}, ("review",), id="unknown capability"),
        pytest.param({"skills": ["deploy-app"]}, ("deploy-app",), id="unknown skill"),
        pytest.param(
            {"tool_overrides": {"deploy": {"name": "ship"}}}, ("deploy",), id="unknown override"
        ),
        pytest.param(
            {"permission_policy": "reviewer", "tools": ["deploy"]},
            ("deploy", "reviewer"),
            id="unknown policy and tool",
        ),
    ],
)
def test_an_unknown_policy_tool_capability_or_skill_refuses_only_that_agent(
    fields: dict[str, object], unknown: tuple[str, ...]
) -> None:
    known = agent(tools=("get_current_time",), capabilities=("chat",))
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
            "skills": [],
            "permission_policy": "code",
            **fields,
        }
    )
    loaded, refused = load_agents(yaml.safe_dump(items))
    assert loaded == [known]
    assert refused == [RefusedAgent(id=unknown_id, unknown=unknown)]


@pytest.mark.parametrize(
    ("text", "error", "message"),
    [
        pytest.param("[unclosed\n", ValueError, "not valid YAML", id="not yaml"),
        pytest.param("5\n", TypeError, "not a list", id="a scalar"),
    ],
)
def test_unreadable_agent_definitions_raise(
    text: str, error: type[Exception], message: str
) -> None:
    with pytest.raises(error, match=message):
        load_agents(text)


def test_a_bad_field_other_than_the_policy_still_raises() -> None:
    items = yaml.safe_load(dump_agents([agent()]))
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


def test_project_settings_round_trip_through_yaml() -> None:
    settings = ProjectSettings(requirements_draft_timeout_minutes=45)
    assert load_project_settings(dump_project_settings(settings)) == settings


def test_an_older_runtime_reads_project_settings_that_gained_a_field() -> None:
    text = "requirements_draft_timeout_minutes: 45\nadded_later: true\n"
    assert load_project_settings(text).requirements_draft_timeout_minutes == 45
