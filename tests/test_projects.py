import base64
from collections.abc import Iterator
from datetime import datetime
from typing import Any
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from asf_control_plane.db import create_db_engine
from asf_control_plane.dependencies import get_engine
from asf_control_plane.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

PROJECTS = "/api/v1/projects"
DEMO = {"slug": "demo", "name": "Demo"}


@pytest.fixture
def engine(alembic_config: Config, database_url: str) -> Iterator[Engine]:
    command.upgrade(alembic_config, "head")
    engine = create_db_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE projects"))
    yield engine
    engine.dispose()


@pytest.fixture
def client(engine: Engine) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_engine] = lambda: engine
    return TestClient(app, base_url="http://localhost")


def run_sql(engine: Engine, sql: str) -> None:
    with engine.begin() as connection:
        connection.execute(text(sql))


def create(client: TestClient, **fields: object) -> dict[str, Any]:
    response = client.post(PROJECTS, json={**DEMO, **fields})
    assert response.status_code == 201
    return response.json()


def test_create_returns_the_project_and_its_location(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ASF_HARNESS_VERSION", "1.2.3")
    response = client.post(PROJECTS, json={**DEMO, "max_sandboxes": 2})
    project = response.json()
    assert response.status_code == 201
    assert response.headers["location"] == f"{PROJECTS}/{project['id']}"
    assert project | {"id": None, "created_at": None, "updated_at": None} == {
        "id": None,
        "slug": "demo",
        "name": "Demo",
        "description": "",
        "status": "active",
        "max_sandboxes": 2,
        "harness_version": "1.2.3",
        "created_at": None,
        "updated_at": None,
    }
    assert client.get(response.headers["location"]).json() == project


def test_create_rejects_a_taken_slug(client: TestClient) -> None:
    create(client)
    response = client.post(PROJECTS, json=DEMO)
    assert response.status_code == 409
    assert response.json()["detail"] == "The slug is already taken."


@pytest.mark.parametrize(
    ("method", "path", "body", "field"),
    [
        pytest.param("POST", "", {**DEMO, "slug": "Demo"}, "slug", id="bad-slug"),
        pytest.param("POST", "", {**DEMO, "name": "a\x00b"}, "name", id="nul-in-name"),
        pytest.param("POST", "", {**DEMO, "max_sandboxes": 0}, "max_sandboxes", id="no-sandboxes"),
        pytest.param("PATCH", "/{id}", {"slug": "other"}, "slug", id="slug-is-immutable"),
        pytest.param("GET", "/not-a-uuid", None, "project_id", id="bad-uuid"),
        pytest.param("GET", "?limit=0", None, "limit", id="limit-zero"),
    ],
)
def test_invalid_input_is_422(
    client: TestClient, method: str, path: str, body: dict[str, Any] | None, field: str
) -> None:
    project = create(client, slug="existing")
    response = client.request(method, PROJECTS + path.format(id=project["id"]), json=body)
    assert response.status_code == 422
    assert [error["loc"][-1] for error in response.json()["errors"]] == [field]


def test_list_pages_newest_first(client: TestClient) -> None:
    slugs = [create(client, slug=f"p{i}")["slug"] for i in range(3)]
    first = client.get(PROJECTS, params={"limit": 2}).json()
    second = client.get(PROJECTS, params={"limit": 2, "cursor": first["next_cursor"]}).json()
    assert [p["slug"] for p in first["items"] + second["items"]] == slugs[::-1]
    assert second["next_cursor"] is None


def test_list_omits_deleted_projects(client: TestClient, engine: Engine) -> None:
    create(client, slug="gone")
    create(client, slug="kept")
    run_sql(engine, "UPDATE projects SET status = 'deleted' WHERE slug = 'gone'")
    assert [p["slug"] for p in client.get(PROJECTS).json()["items"]] == ["kept"]


def test_list_breaks_creation_time_ties_by_id(client: TestClient, engine: Engine) -> None:
    ids = [create(client, slug=f"p{i}")["id"] for i in range(3)]
    run_sql(engine, "UPDATE projects SET created_at = now()")
    first = client.get(PROJECTS, params={"limit": 2}).json()
    second = client.get(PROJECTS, params={"limit": 2, "cursor": first["next_cursor"]}).json()
    assert [p["id"] for p in first["items"] + second["items"]] == sorted(ids, reverse=True)


def encode_bookmark(bookmark: str) -> str:
    return base64.urlsafe_b64encode(bookmark.encode()).decode()


@pytest.mark.parametrize(
    "cursor",
    [
        pytest.param("not-a-cursor", id="not-base64"),
        pytest.param(encode_bookmark("no-direction"), id="not-a-bookmark"),
        pytest.param(encode_bookmark("<s:x~s:y"), id="backwards"),
        pytest.param(encode_bookmark(">s:x~s:y"), id="wrong-types"),
        pytest.param(encode_bookmark(">i:1"), id="wrong-arity"),
        pytest.param(encode_bookmark(">s:2026-12-06T00:00:00+00:00~i:1"), id="wrong-id-type"),
        pytest.param(encode_bookmark(">s:not-a-time~s:x"), id="bad-value"),
    ],
)
def test_list_rejects_an_invalid_cursor(client: TestClient, cursor: str) -> None:
    create(client)
    response = client.get(PROJECTS, params={"cursor": cursor})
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
    assert datetime.fromisoformat(updated["updated_at"]) > datetime.fromisoformat(
        project["updated_at"]
    )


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
