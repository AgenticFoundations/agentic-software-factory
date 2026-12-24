import threading
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from asf_control_plane.agents.service import CATALOG, load_catalog, published_agents
from asf_control_plane.common import ProjectState
from conftest import PROJECTS, create_project, set_state
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import Engine


def add(client: TestClient, project_id: str, **fields: object) -> dict[str, Any]:
    response = client.post(
        f"{PROJECTS}/{project_id}/agents", json={"agent_key": "greeting", **fields}
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_the_catalog_lists_and_gets_definitions(client: TestClient) -> None:
    items = client.get("/api/v1/agents").json()["items"]
    keys = [d["key"] for d in items]
    assert keys == sorted(keys)
    greeting = client.get("/api/v1/agents/greeting").json()
    assert greeting == next(d for d in items if d["key"] == "greeting")
    assert greeting["permission_policy"] == "read_only"
    assert (greeting["tools"], greeting["capabilities"]) == (["get_current_time"], ["chat"])
    developer = client.get("/api/v1/agents/developer").json()
    assert (developer["tools"], developer["capabilities"]) == ([], ["code_write"])
    manager = client.get("/api/v1/agents/product-manager").json()
    assert manager["permission_policy"] == "docs_only"
    assert (manager["tools"], manager["capabilities"]) == (
        ["get_current_time"],
        ["chat", "code_write"],
    )
    missing = client.get("/api/v1/agents/nope")
    assert (missing.status_code, missing.json()["detail"]) == (
        404,
        "No agent definition has this key.",
    )


def test_add_returns_the_agent_and_its_location(client: TestClient) -> None:
    project_id = create_project(client)["id"]
    response = client.post(f"{PROJECTS}/{project_id}/agents", json={"agent_key": "greeting"})
    agent = response.json()
    assert response.status_code == 201
    assert agent | {"id": None, "created_at": None} == {
        "id": None,
        "project_id": project_id,
        "agent_key": "greeting",
        "name": "greeting-1",
        "created_at": None,
    }
    assert client.get(response.headers["location"]).json() == agent


def test_default_names_take_the_lowest_free_number(client: TestClient) -> None:
    project_id = create_project(client)["id"]
    first = add(client, project_id)
    add(client, project_id)
    client.delete(f"{PROJECTS}/{project_id}/agents/{first['id']}")
    assert add(client, project_id)["name"] == "greeting-1"
    assert add(client, project_id)["name"] == "greeting-3"


def test_concurrent_adds_get_distinct_default_names(client: TestClient) -> None:
    project_id = create_project(client)["id"]
    names: list[str] = []
    threads = [
        threading.Thread(target=lambda: names.append(add(client, project_id)["name"]))
        for _ in range(4)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(names) == ["greeting-1", "greeting-2", "greeting-3", "greeting-4"]


def test_names_are_unique_per_project_only(client: TestClient) -> None:
    project_id = create_project(client)["id"]
    add(client, project_id, name="helper")
    taken = client.post(
        f"{PROJECTS}/{project_id}/agents", json={"agent_key": "greeting", "name": "helper"}
    )
    assert (taken.status_code, taken.json()["detail"]) == (
        409,
        "The project already has an agent with this name.",
    )
    other = create_project(client, slug="other")["id"]
    assert add(client, other, name="helper")["name"] == "helper"


def test_list_pages_by_name_and_only_the_projects_own(client: TestClient) -> None:
    project_id = create_project(client)["id"]
    for name in ["c", "a", "b"]:
        add(client, project_id, name=name)
    add(client, create_project(client, slug="other")["id"], name="other")
    url = f"{PROJECTS}/{project_id}/agents"
    first = client.get(url, params={"limit": 2}).json()
    second = client.get(url, params={"limit": 2, "cursor": first["next_cursor"]}).json()
    assert [a["name"] for a in first["items"] + second["items"]] == ["a", "b", "c"]
    assert second["next_cursor"] is None


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        pytest.param("POST", "agents", {"agent_key": "greeting"}, id="add"),
        pytest.param("GET", "agents", None, id="list"),
        pytest.param("GET", f"agents/{uuid4()}", None, id="get"),
        pytest.param("DELETE", f"agents/{uuid4()}", None, id="remove"),
    ],
)
def test_unknown_project_is_404(
    client: TestClient, method: str, path: str, body: dict[str, str] | None
) -> None:
    response = client.request(method, f"{PROJECTS}/{uuid4()}/{path}", json=body)
    assert (response.status_code, response.json()["detail"]) == (404, "Project not found.")


def test_unknown_definition_or_agent_is_404(client: TestClient) -> None:
    project_id = create_project(client)["id"]
    url = f"{PROJECTS}/{project_id}/agents"
    assert client.post(url, json={"agent_key": "nope"}).status_code == 404
    assert client.get(f"{url}/{uuid4()}").status_code == 404
    assert client.delete(f"{url}/{uuid4()}").status_code == 404


def test_an_agent_is_reached_only_through_its_own_project(client: TestClient) -> None:
    agent = add(client, create_project(client)["id"])
    other = create_project(client, slug="other")["id"]
    assert client.get(f"{PROJECTS}/{other}/agents/{agent['id']}").status_code == 404
    assert client.delete(f"{PROJECTS}/{other}/agents/{agent['id']}").status_code == 404


def test_removed_agents_are_gone(client: TestClient) -> None:
    project_id = create_project(client)["id"]
    agent = add(client, project_id)
    url = f"{PROJECTS}/{project_id}/agents/{agent['id']}"
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404
    assert client.get(f"{PROJECTS}/{project_id}/agents").json()["items"] == []


@pytest.mark.parametrize("state", ["deleting", "deleted"])
def test_a_deleted_projects_agents_can_be_read_but_not_changed(
    client: TestClient, engine: Engine, state: ProjectState
) -> None:
    project_id = create_project(client)["id"]
    agent = add(client, project_id)
    set_state(engine, project_id, state)
    url = f"{PROJECTS}/{project_id}/agents"
    assert client.get(url).json()["items"] == [agent]
    assert client.get(f"{url}/{agent['id']}").json() == agent
    for response in [
        client.post(url, json={"agent_key": "greeting"}),
        client.delete(f"{url}/{agent['id']}"),
    ]:
        assert response.status_code == 409
        assert response.json()["detail"] == (
            "The project is deleted or being deleted; its agents can't be changed."
        )


def test_catalog_files_are_keyed_by_name_and_reject_unknown_fields(tmp_path: Path) -> None:
    (tmp_path / "helper.yaml").write_text(
        "name: Helper\ndescription: Helps.\nsystem_prompt: Be kind.\n"
        "permission_policy: read_only\ntools: []\ncapabilities: [chat]\nskills: []\n"
    )
    assert load_catalog(tmp_path)["helper"].key == "helper"
    (tmp_path / "typo.yaml").write_text(
        "name: T\ndescription: T.\nsystem_promt: T\n"
        "permission_policy: read_only\ntools: []\ncapabilities: []\nskills: []\n"
    )
    with pytest.raises(ValidationError, match="system_promt"):
        load_catalog(tmp_path)


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"agent_key": "greeting", "name": ""}, id="empty-name"),
        pytest.param({"agent_key": "greeting", "name": "x" * 61}, id="name-too-long"),
        pytest.param({"agent_key": "greeting", "name": "a\x00b"}, id="nul-in-name"),
        pytest.param({"agent_key": "greeting", "name": "a\x85b"}, id="control-character"),
        pytest.param({"agent_key": "greeting", "name": "a\u202eb"}, id="direction-override"),
        pytest.param({"agent_key": "Greeting"}, id="key-not-lowercase"),
        pytest.param({"agent_key": "k" * 41}, id="key-too-long"),
    ],
)
def test_invalid_agents_are_422(client: TestClient, body: dict[str, str]) -> None:
    project_id = create_project(client)["id"]
    assert client.post(f"{PROJECTS}/{project_id}/agents", json=body).status_code == 422


def test_a_malformed_agent_id_or_key_is_422(client: TestClient) -> None:
    project_id = create_project(client)["id"]
    assert client.get(f"{PROJECTS}/{project_id}/agents/not-a-uuid").status_code == 422
    assert client.get("/api/v1/agents/Not_A_Key").status_code == 422


def test_a_project_holds_at_most_twenty_agents(client: TestClient) -> None:
    project_id = create_project(client)["id"]
    for _ in range(20):
        add(client, project_id)
    full = client.post(f"{PROJECTS}/{project_id}/agents", json={"agent_key": "greeting"})
    assert (full.status_code, full.json()["detail"]) == (
        409,
        "The project already has the maximum of 20 agents.",
    )


def test_removing_from_a_deleted_project_is_409_even_for_an_unknown_agent(
    client: TestClient, engine: Engine
) -> None:
    project_id = create_project(client)["id"]
    set_state(engine, project_id, "deleted")
    assert client.delete(f"{PROJECTS}/{project_id}/agents/{uuid4()}").status_code == 409


def test_catalog_file_names_must_be_valid_keys(tmp_path: Path) -> None:
    (tmp_path / "Bad_Name.yaml").write_text(
        "name: B\ndescription: B.\nsystem_prompt: B\n"
        "permission_policy: read_only\ntools: []\ncapabilities: []\nskills: []\n"
    )
    with pytest.raises(ValidationError, match="key"):
        load_catalog(tmp_path)


LOAD_ERRORS = [
    pytest.param(
        "name: H\ndescription: H.\nsystem_prompt: H\npermission_policy: sandbox\n"
        "tools: []\ncapabilities: []\nskills: []\n",
        "Input should be",
        id="unknown-permission-policy",
    ),
    pytest.param(
        "name: H\ndescription: H.\nsystem_prompt: H\npermission_policy: code\n"
        "tools: [run_command]\ncapabilities: []\nskills: []\n",
        "Input should be",
        id="unknown-tool",
    ),
    pytest.param(
        "name: H\ndescription: H.\nsystem_prompt: H\npermission_policy: code\n"
        "tools: []\ncapabilities: []\nskills: [deploy-app]\n",
        "Input should be",
        id="unknown-skill",
    ),
    pytest.param(
        "name: H\ndescription: H.\nsystem_prompt: H\npermission_policy: code\n"
        "tools: [get_current_time]\ncapabilities: []\nskills: []\n"
        "tool_overrides: {get_current_time: {descripton: The time.}}\n",
        "descripton",
        id="override-typo",
    ),
    pytest.param(
        "name: H\ndescription: H.\nsystem_prompt: H\npermission_policy: code\n"
        "tools: []\ncapabilities: []\nskills: []\n"
        "tool_overrides: {get_current_time: {name: now}}\n",
        "not listed in tools",
        id="override-for-unlisted-tool",
    ),
    pytest.param(
        "name: H\ndescription: H.\nsystem_prompt: H\npermission_policy: code\n"
        "tools: [get_current_time]\ncapabilities: []\nskills: []\n"
        "tool_overrides: {get_current_time: {name: what time}}\n",
        "should match pattern",
        id="override-name-a-model-cannot-call",
    ),
]


@pytest.mark.parametrize(("body", "message"), LOAD_ERRORS)
def test_a_bad_definition_stops_the_control_plane_from_starting(
    tmp_path: Path, body: str, message: str
) -> None:
    (tmp_path / "helper.yaml").write_text(body)
    with pytest.raises(ValidationError, match=message):
        load_catalog(tmp_path)


def test_published_agents_carry_their_policy_and_skills(client: TestClient, engine: Engine) -> None:
    project_id = create_project(client)["id"]
    add(client, project_id)
    add(client, project_id, agent_key="developer")
    with engine.begin() as connection:
        published = published_agents(connection)
    names = {
        agent.name: (agent.permission_policy, agent.skills)
        for agent in published[next(iter(published))]
    }
    developer = CATALOG["developer"]
    assert names == {
        "greeting-1": ("read_only", ()),
        "developer-1": (developer.permission_policy, tuple(developer.skills)),
    }


@pytest.mark.parametrize("key", sorted(CATALOG))
def test_each_definition_tells_its_agent_when_to_load_each_skill(key: str) -> None:
    definition = CATALOG[key]
    assert all(f"`{skill}`" in definition.system_prompt for skill in definition.skills)
