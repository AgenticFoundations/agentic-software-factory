from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from asf_control_plane.db import create_db_engine
from asf_control_plane.dependencies import get_engine
from asf_control_plane.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import text

PROJECTS = "/api/v1/projects"
DEMO = {"slug": "demo", "name": "Demo"}


@pytest.fixture
def client(alembic_config: Config, database_url: str) -> Iterator[TestClient]:
    command.upgrade(alembic_config, "head")
    engine = create_db_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE projects"))
    app = create_app()
    app.dependency_overrides[get_engine] = lambda: engine
    yield TestClient(app, base_url="http://localhost")
    engine.dispose()


def create(client: TestClient, **fields: object) -> dict[str, Any]:
    response = client.post(PROJECTS, json={**DEMO, **fields})
    assert response.status_code == 201
    return response.json()


def test_create_returns_the_project_and_its_location(client: TestClient) -> None:
    response = client.post(PROJECTS, json={**DEMO, "max_sandboxes": 2})
    project = response.json()
    assert response.status_code == 201
    assert response.headers["location"] == f"http://localhost{PROJECTS}/{project['id']}"
    assert project | {"id": None, "created_at": None, "updated_at": None} == {
        "id": None,
        "slug": "demo",
        "name": "Demo",
        "description": "",
        "status": "active",
        "max_sandboxes": 2,
        "harness_version": "0.1.0",
        "created_at": None,
        "updated_at": None,
    }
    assert client.get(response.headers["location"]).json() == project


@pytest.mark.parametrize(
    ("body", "status", "detail"),
    [
        pytest.param(DEMO, 409, "The slug is already taken.", id="slug-taken"),
        pytest.param(
            {"slug": "other", "name": "Other", "agents": ["coder"]},
            404,
            "A key in `agents` matches no agent definition.",
            id="unknown-agent",
        ),
    ],
)
def test_create_rejects(client: TestClient, body: dict[str, Any], status: int, detail: str) -> None:
    create(client)
    response = client.post(PROJECTS, json=body)
    assert response.status_code == status
    assert response.json()["detail"] == detail


def test_list_pages_newest_first(client: TestClient) -> None:
    slugs = [create(client, slug=f"p{i}")["slug"] for i in range(3)]
    first = client.get(PROJECTS, params={"limit": 2}).json()
    second = client.get(PROJECTS, params={"limit": 2, "cursor": first["next_cursor"]}).json()
    assert [p["slug"] for p in first["items"] + second["items"]] == slugs[::-1]
    assert second["next_cursor"] is None


def test_list_rejects_a_forged_cursor(client: TestClient) -> None:
    response = client.get(PROJECTS, params={"cursor": "not-a-cursor"})
    assert response.status_code == 400
    assert response.json()["detail"] == "The cursor is invalid."


def test_update_changes_only_the_fields_sent(client: TestClient) -> None:
    project = create(client, description="Before")
    response = client.patch(
        f"{PROJECTS}/{project['id']}", json={"name": "After", "description": None}
    )
    updated = response.json()
    assert response.status_code == 200
    assert (updated["name"], updated["description"]) == ("After", "Before")
    assert updated["updated_at"] > project["updated_at"]


@pytest.mark.parametrize(
    ("method", "body"),
    [pytest.param("GET", None, id="get"), pytest.param("PATCH", {"name": "x"}, id="update")],
)
def test_unknown_project_is_404(
    client: TestClient, method: str, body: dict[str, str] | None
) -> None:
    response = client.request(method, f"{PROJECTS}/{uuid4()}", json=body)
    assert response.status_code == 404
    assert response.json()["detail"] == "Project not found."
