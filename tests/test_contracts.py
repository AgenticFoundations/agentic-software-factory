import json
from pathlib import Path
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
from asf_contracts.tools import CLIENT_TOOLS, load_client_tool_catalog
from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict, ValidationError
from pydantic_ai.tools import ToolDefinition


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
            "permission_policy": "code",
            **overrides,
        }
    )


def test_published_agents_round_trip_through_yaml() -> None:
    published = agent(system_prompt="Multi-line\nprompt: with a colon.")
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
        pytest.param({"tools": ["shell", "deploy"]}, ("deploy",), id="unknown tool"),
        pytest.param(
            {"permission_policy": "reviewer", "tools": ["deploy"]},
            ("deploy", "reviewer"),
            id="unknown policy and tool",
        ),
    ],
)
def test_an_unknown_policy_or_tool_refuses_only_that_agent(
    fields: dict[str, object], unknown: tuple[str, ...]
) -> None:
    known = agent(tools=("read_file", "shell"))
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
            "permission_policy": "code",
            **fields,
        }
    )
    loaded, refused = load_agents(yaml.safe_dump(items))
    assert loaded == [known]
    assert refused == [RefusedAgent(id=unknown_id, unknown=unknown)]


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


def write_tools(directory: Path, tools: dict[str, dict[str, object]]) -> Path:
    for file_name, tool in tools.items():
        (directory / file_name).write_text(json.dumps(tool))
    return directory


def tool(name: str) -> dict[str, object]:
    return {"name": name, "description": "Asks.", "parameters_json_schema": {"type": "object"}}


@pytest.mark.parametrize(
    ("tools", "message"),
    [
        pytest.param({}, "empty", id="empty"),
        pytest.param({"ask.json": tool("ask_user")}, "named after", id="misnamed file"),
        pytest.param({"Ask-User.json": tool("Ask-User")}, "invalid names", id="invalid name"),
        pytest.param({"shell.json": tool("shell")}, "coding tool names", id="coding tool name"),
    ],
)
def test_a_bad_client_tool_catalog_is_refused(
    tmp_path: Path, tools: dict[str, dict[str, object]], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        load_client_tool_catalog(write_tools(tmp_path, tools))


def test_a_misspelled_client_tool_key_is_refused(tmp_path: Path) -> None:
    misspelled = {"name": "x", "parameters": {"type": "object"}}
    with pytest.raises(ValidationError, match="parameters"):
        load_client_tool_catalog(write_tools(tmp_path, {"x.json": misspelled}))


@pytest.mark.parametrize("client_tool", CLIENT_TOOLS, ids=lambda t: t.name)
def test_each_client_tool_has_a_valid_object_schema(client_tool: ToolDefinition) -> None:
    Draft202012Validator.check_schema(client_tool.parameters_json_schema)
    assert client_tool.parameters_json_schema["type"] == "object"
    assert client_tool.description


def test_an_agent_may_list_a_client_tool() -> None:
    assert agent(tools=("ask_user", "shell")).tools == ("ask_user", "shell")
