import base64
from collections.abc import Iterator
from datetime import datetime
from typing import Any
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from asf_control_plane.db import create_db_engine
from asf_control_plane.dependencies import get_engine, get_resources
from asf_control_plane.errors import ControlPlaneError
from asf_control_plane.main import create_app
from asf_control_plane.projects.errors import SlugTakenError
from asf_control_plane.resources.interface import (
    ProjectRef,
    ResourcesConflictError,
    ResourcesRejectedError,
    ResourcesUnavailableError,
)
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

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


class FakeResources:
    def __init__(self) -> None:
        self.slugs: set[str] = set()
        self.removed: list[str] = []
        self.error: ControlPlaneError | None = None

    def ensure(self, project: ProjectRef) -> None:
        if self.error:
            raise self.error
        self.slugs.add(project.slug)

    def remove(self, project: ProjectRef) -> None:
        self.removed.append(project.slug)
        if self.error:
            raise self.error
        self.slugs.discard(project.slug)


@pytest.fixture
def resources() -> FakeResources:
    return FakeResources()


@pytest.fixture
def client(engine: Engine, resources: FakeResources) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_engine] = lambda: engine
    app.dependency_overrides[get_resources] = lambda: resources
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


def test_create_ensures_the_resources(client: TestClient, resources: FakeResources) -> None:
    create(client)
    assert resources.slugs == {"demo"}


RESOURCE_FAILURES = [
    pytest.param(ResourcesRejectedError(), id="rejected"),
    pytest.param(ResourcesUnavailableError(), id="unavailable"),
]


@pytest.mark.parametrize("error", RESOURCE_FAILURES)
def test_create_leaves_nothing_when_resources_fail(
    client: TestClient, resources: FakeResources, error: ControlPlaneError
) -> None:
    resources.error = error
    response = client.post(PROJECTS, json=DEMO)
    assert (response.status_code, response.json()["detail"]) == (error.status, error.detail)
    assert client.get(PROJECTS).json()["items"] == []
    assert resources.removed == ["demo"]


def test_create_reports_a_name_held_by_other_resources_as_a_taken_slug(
    client: TestClient, resources: FakeResources
) -> None:
    resources.error = ResourcesConflictError()
    response = client.post(PROJECTS, json=DEMO)
    assert (response.status_code, response.json()["detail"]) == (409, SlugTakenError.detail)
    assert resources.removed == []


def test_create_removes_the_resources_when_saving_fails(
    client: TestClient, resources: FakeResources, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(_session: Session) -> None:
        raise OperationalError("COMMIT", {}, Exception("connection lost"))

    monkeypatch.setattr(Session, "commit", fail)
    unraised = TestClient(client.app, base_url="http://localhost", raise_server_exceptions=False)
    assert unraised.post(PROJECTS, json=DEMO).status_code == 500
    monkeypatch.undo()
    assert resources.slugs == set()
    assert client.get(PROJECTS).json()["items"] == []


def test_create_rejects_a_taken_slug(client: TestClient) -> None:
    create(client)
    response = client.post(PROJECTS, json=DEMO)
    assert response.status_code == 409
    assert response.json()["detail"] == "The slug is already taken."


@pytest.mark.parametrize(
    ("method", "path", "body", "field"),
    [
        pytest.param("POST", "", {**DEMO, "slug": "Demo"}, "slug", id="bad-slug"),
        pytest.param("POST", "", {**DEMO, "slug": "system"}, "slug", id="reserved-slug"),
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
    ("method", "path", "body"),
    [
        pytest.param("GET", "", None, id="get"),
        pytest.param("PATCH", "", {"name": "x"}, id="update"),
        pytest.param("POST", "/stop", None, id="stop"),
        pytest.param("POST", "/start", None, id="start"),
        pytest.param("DELETE", "", None, id="delete"),
    ],
)
def test_unknown_project_is_404(
    client: TestClient, method: str, path: str, body: dict[str, str] | None
) -> None:
    response = client.request(method, f"{PROJECTS}/{uuid4()}{path}", json=body)
    assert response.status_code == 404
    assert response.json()["detail"] == "Project not found."


def run_action(client: TestClient, project: dict[str, Any], action: str) -> tuple[int, Any]:
    url = f"{PROJECTS}/{project['id']}"
    if action == "delete":
        response = client.delete(url)
    elif action == "update":
        response = client.patch(url, json={"name": "Renamed"})
    else:
        response = client.post(f"{url}/{action}")
    return response.status_code, response.json()


@pytest.mark.parametrize(
    ("steps", "status"),
    [
        pytest.param(["stop"], "stopped", id="stop"),
        pytest.param(["stop", "start"], "active", id="start"),
        pytest.param(["delete"], "deleted", id="delete-active"),
        pytest.param(["stop", "delete"], "deleted", id="delete-stopped"),
    ],
)
def test_lifecycle_changes_the_status(client: TestClient, steps: list[str], status: str) -> None:
    project = create(client)
    results = [run_action(client, project, step) for step in steps]
    assert all(code == 200 for code, _ in results)
    assert results[-1][1]["status"] == status
    assert client.get(f"{PROJECTS}/{project['id']}").json()["status"] == status


@pytest.mark.parametrize(
    ("steps", "detail"),
    [
        pytest.param(["stop", "stop"], "The project is not active.", id="stop-stopped"),
        pytest.param(["delete", "stop"], "The project is not active.", id="stop-deleted"),
        pytest.param(["start"], "The project is not stopped.", id="start-active"),
        pytest.param(["delete", "start"], "The project is not stopped.", id="start-deleted"),
        pytest.param(["delete", "delete"], "The project is already deleted.", id="delete-twice"),
        pytest.param(["delete", "update"], "The project is already deleted.", id="update-deleted"),
    ],
)
def test_invalid_transition_is_409(client: TestClient, steps: list[str], detail: str) -> None:
    project = create(client)
    *before, last = steps
    for step in before:
        assert run_action(client, project, step)[0] == 200
    code, body = run_action(client, project, last)
    assert (code, body["detail"]) == (409, detail)


def test_delete_removes_the_resources_and_keeps_the_slug_taken(
    client: TestClient, resources: FakeResources
) -> None:
    project = create(client)
    assert run_action(client, project, "delete")[0] == 200
    assert resources.slugs == set()
    assert client.post(PROJECTS, json=DEMO).status_code == 409


@pytest.mark.parametrize("error", RESOURCE_FAILURES)
def test_delete_keeps_the_project_when_resources_fail(
    client: TestClient, resources: FakeResources, error: ControlPlaneError
) -> None:
    project = create(client)
    resources.error = error
    assert run_action(client, project, "delete")[0] == error.status
    assert client.get(f"{PROJECTS}/{project['id']}").json()["status"] == "active"
