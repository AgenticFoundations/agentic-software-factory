import base64
import threading
import time
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from asf_control_plane.db import create_db_engine
from asf_control_plane.dependencies import get_engine
from asf_control_plane.errors import ControlPlaneError
from asf_control_plane.main import create_app
from asf_control_plane.projects.entities import ProjectRecord
from asf_control_plane.projects.reconciler import (
    UNEXPECTED_ERROR,
    Reconciler,
    retry_delay,
    sync_next,
)
from asf_control_plane.resources.interface import (
    ProjectRef,
    Resources,
    ResourcesConflictError,
    ResourcesRejectedError,
    ResourcesUnavailableError,
)
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session
from structlog.testing import capture_logs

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
        self.crash_on: str | None = None
        self.removal_finished = True
        self.during_ensure: Callable[[], object] | None = None

    def ensure(self, project: ProjectRef) -> None:
        if self.during_ensure:
            self.during_ensure()
        if project.slug == self.crash_on:
            raise RuntimeError
        if self.error:
            raise self.error
        self.slugs.add(project.slug)

    def remove(self, project: ProjectRef) -> bool:
        self.removed.append(project.slug)
        if self.error:
            raise self.error
        self.slugs.discard(project.slug)
        return self.removal_finished


@pytest.fixture
def resources() -> FakeResources:
    return FakeResources()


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


def reconcile(engine: Engine, resources: Resources) -> None:
    with Session(engine) as session:
        while sync_next(session, lambda: resources):
            pass


def make_due(engine: Engine) -> None:
    run_sql(engine, "UPDATE projects SET next_sync_at = now() WHERE next_sync_at IS NOT NULL")


def project_of(client: TestClient, project: dict[str, Any]) -> dict[str, Any]:
    return client.get(f"{PROJECTS}/{project['id']}").json()


def run_action(client: TestClient, project: dict[str, Any], action: str) -> tuple[int, Any]:
    url = f"{PROJECTS}/{project['id']}"
    if action == "delete":
        response = client.delete(url)
    elif action == "update":
        response = client.patch(url, json={"name": "Renamed"})
    else:
        response = client.post(f"{url}/{action}")
    return response.status_code, response.json()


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
        "state": "creating",
        "state_reason": None,
        "max_sandboxes": 2,
        "harness_version": "1.2.3",
        "created_at": None,
        "updated_at": None,
    }
    assert client.get(response.headers["location"]).json() == project


def test_a_new_project_becomes_active_in_the_background(
    client: TestClient, engine: Engine, resources: FakeResources
) -> None:
    project = create(client)
    assert resources.slugs == set()
    reconcile(engine, resources)
    assert resources.slugs == {"demo"}
    assert project_of(client, project)["state"] == "active"


RESOURCE_FAILURES = [
    pytest.param(ResourcesRejectedError(), id="rejected"),
    pytest.param(ResourcesUnavailableError(), id="unavailable"),
    pytest.param(ResourcesConflictError(), id="name-taken"),
]


@pytest.mark.parametrize("error", RESOURCE_FAILURES)
def test_a_failed_attempt_keeps_the_state_says_why_and_is_retried(
    client: TestClient, engine: Engine, resources: FakeResources, error: ControlPlaneError
) -> None:
    project = create(client)
    resources.error = error
    reconcile(engine, resources)
    failed = project_of(client, project)
    assert (failed["state"], failed["state_reason"]) == ("creating", error.detail)
    resources.error = None
    reconcile(engine, resources)
    assert project_of(client, project)["state"] == "creating"
    assert client.post(f"{PROJECTS}/{project['id']}/sync").status_code == 202
    reconcile(engine, resources)
    recovered = project_of(client, project)
    assert (recovered["state"], recovered["state_reason"]) == ("active", None)


def test_a_settled_project_that_cant_be_repaired_stays_settled_with_a_reason(
    client: TestClient, engine: Engine, resources: FakeResources
) -> None:
    project = create(client)
    reconcile(engine, resources)
    resources.error = ResourcesUnavailableError()
    make_due(engine)
    reconcile(engine, resources)
    warned = project_of(client, project)
    assert (warned["state"], warned["state_reason"]) == ("active", resources.error.detail)
    resources.error = None
    make_due(engine)
    reconcile(engine, resources)
    assert project_of(client, project)["state_reason"] is None


def test_a_broken_resource_client_shows_on_the_project(client: TestClient, engine: Engine) -> None:
    def unconfigured() -> Resources:
        raise RuntimeError

    project = create(client)
    with Session(engine) as session:
        assert sync_next(session, unconfigured)
    failed = project_of(client, project)
    assert (failed["state"], failed["state_reason"]) == ("creating", UNEXPECTED_ERROR)


@pytest.mark.parametrize(
    ("attempts", "seconds"),
    [
        pytest.param(1, 30, id="first"),
        pytest.param(2, 60, id="doubles"),
        pytest.param(5, 480, id="keeps-doubling"),
        pytest.param(6, 900, id="capped"),
        pytest.param(10_000, 900, id="never-overflows"),
    ],
)
def test_retries_back_off_exponentially(attempts: int, seconds: int) -> None:
    assert retry_delay(attempts) == timedelta(seconds=seconds)


def test_a_repeated_failure_is_logged_once(
    client: TestClient, engine: Engine, resources: FakeResources
) -> None:
    create(client)
    resources.error = ResourcesUnavailableError()
    with capture_logs() as logs:
        for _ in range(3):
            reconcile(engine, resources)
            make_due(engine)
    assert [log["event"] for log in logs].count("project_sync_failed") == 1
    with Session(engine) as session:
        assert session.scalars(select(ProjectRecord.sync_attempts)).one() == 3


def test_an_unexpected_error_does_not_stop_the_reconciler(
    client: TestClient, engine: Engine, resources: FakeResources
) -> None:
    create(client, slug="broken")
    create(client, slug="fine")
    resources.crash_on = "broken"
    reconcile(engine, resources)
    assert resources.slugs == {"fine"}
    broken = client.get(PROJECTS).json()["items"][1]
    assert (broken["state"], broken["state_reason"]) == ("creating", UNEXPECTED_ERROR)


def test_the_reconciler_never_changes_when_a_project_was_last_updated(
    client: TestClient, engine: Engine, resources: FakeResources
) -> None:
    project = create(client)
    reconcile(engine, resources)
    make_due(engine)
    reconcile(engine, resources)
    assert project_of(client, project)["updated_at"] == project["updated_at"]


def test_requests_dont_wait_while_a_project_is_being_synced(
    client: TestClient, engine: Engine, resources: FakeResources
) -> None:
    create(client)

    def lock_without_waiting() -> None:
        with engine.begin() as connection:
            connection.execute(text("SELECT id FROM projects FOR UPDATE NOWAIT"))

    resources.during_ensure = lock_without_waiting
    reconcile(engine, resources)


def test_a_result_for_a_state_changed_meanwhile_is_discarded(
    client: TestClient, engine: Engine, resources: FakeResources
) -> None:
    project = create(client)
    resources.during_ensure = lambda: run_action(client, project, "delete")
    with Session(engine) as session:
        sync_next(session, lambda: resources)
    assert project_of(client, project)["state"] == "deleting"
    resources.during_ensure = None
    reconcile(engine, resources)
    assert project_of(client, project)["state"] == "deleted"


def test_another_reconciler_skips_a_project_being_synced(
    client: TestClient, engine: Engine, resources: FakeResources
) -> None:
    busy = create(client, slug="busy")
    free = create(client, slug="free")
    with Session(engine) as holder:
        holder.execute(
            text("SELECT id FROM projects WHERE id = :id FOR UPDATE"), {"id": busy["id"]}
        )
        reconcile(engine, resources)
        assert resources.slugs == {"free"}
    reconcile(engine, resources)
    assert {project_of(client, p)["state"] for p in (busy, free)} == {"active"}


def test_the_reconciler_thread_syncs_and_stops(
    client: TestClient, engine: Engine, resources: FakeResources
) -> None:
    project = create(client)
    reconciler = Reconciler(engine, lambda: resources)
    reconciler.start()
    deadline = time.monotonic() + 5
    while project_of(client, project)["state"] != "active" and time.monotonic() < deadline:
        time.sleep(0.05)
    reconciler.stop()
    assert project_of(client, project)["state"] == "active"
    assert not any(thread.name == "reconciler" for thread in threading.enumerate())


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


def test_list_omits_projects_being_deleted_or_deleted(client: TestClient, engine: Engine) -> None:
    create(client, slug="deleting")
    create(client, slug="deleted")
    create(client, slug="kept")
    run_sql(engine, "UPDATE projects SET state = slug WHERE slug IN ('deleting', 'deleted')")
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
        pytest.param("POST", "/sync", None, id="sync"),
    ],
)
def test_unknown_project_is_404(
    client: TestClient, method: str, path: str, body: dict[str, str] | None
) -> None:
    response = client.request(method, f"{PROJECTS}/{uuid4()}{path}", json=body)
    assert response.status_code == 404
    assert response.json()["detail"] == "Project not found."


TRANSITIONS = {"stop": "stopping", "start": "starting", "delete": "deleting"}


@pytest.mark.parametrize(
    ("steps", "settled"),
    [
        pytest.param(["stop"], "stopped", id="stop"),
        pytest.param(["stop", "start"], "active", id="start"),
        pytest.param(["delete"], "deleted", id="delete-active"),
        pytest.param(["stop", "delete"], "deleted", id="delete-stopped"),
    ],
)
def test_each_action_moves_the_project_then_settles_it(
    client: TestClient, engine: Engine, resources: FakeResources, steps: list[str], settled: str
) -> None:
    project = create(client)
    reconcile(engine, resources)
    for step in steps:
        code, moved = run_action(client, project, step)
        assert (code, moved["state"]) == (200, TRANSITIONS[step])
        reconcile(engine, resources)
    assert project_of(client, project)["state"] == settled


def test_a_project_being_created_can_be_deleted(
    client: TestClient, engine: Engine, resources: FakeResources
) -> None:
    project = create(client)
    assert run_action(client, project, "delete")[1]["state"] == "deleting"
    reconcile(engine, resources)
    assert project_of(client, project)["state"] == "deleted"


@pytest.mark.parametrize(
    ("steps", "detail"),
    [
        pytest.param(["stop"], "The project is not active.", id="stop-creating"),
        pytest.param(["settle", "stop", "stop"], "The project is not active.", id="stop-stopping"),
        pytest.param(["settle", "start"], "The project is not stopped.", id="start-active"),
        pytest.param(
            ["settle", "delete", "start"], "The project is not stopped.", id="start-deleting"
        ),
        pytest.param(
            ["settle", "delete", "delete"], "The project is already deleted.", id="delete-twice"
        ),
        pytest.param(
            ["settle", "delete", "update"], "The project is already deleted.", id="update-deleting"
        ),
    ],
)
def test_actions_are_refused_in_states_that_dont_allow_them(
    client: TestClient, engine: Engine, resources: FakeResources, steps: list[str], detail: str
) -> None:
    project = create(client)
    *before, last = steps
    for step in before:
        if step == "settle":
            reconcile(engine, resources)
        else:
            assert run_action(client, project, step)[0] == 200
    code, body = run_action(client, project, last)
    assert (code, body["detail"]) == (409, detail)


def test_delete_settles_only_once_everything_is_gone_and_keeps_the_slug_taken(
    client: TestClient, engine: Engine, resources: FakeResources
) -> None:
    project = create(client)
    reconcile(engine, resources)
    run_action(client, project, "delete")
    resources.removal_finished = False
    reconcile(engine, resources)
    assert project_of(client, project)["state"] == "deleting"
    resources.removal_finished = True
    make_due(engine)
    reconcile(engine, resources)
    assert project_of(client, project)["state"] == "deleted"
    assert client.post(PROJECTS, json=DEMO).status_code == 409


def test_a_deleted_project_is_not_checked_again(
    client: TestClient, engine: Engine, resources: FakeResources
) -> None:
    project = create(client)
    run_action(client, project, "delete")
    reconcile(engine, resources)
    make_due(engine)
    reconcile(engine, resources)
    assert resources.removed == ["demo"]
    with Session(engine) as session:
        assert session.scalars(select(ProjectRecord.next_sync_at)).one() is None


def test_a_deleted_project_can_still_be_synced(client: TestClient) -> None:
    project = create(client)
    run_action(client, project, "delete")
    assert client.post(f"{PROJECTS}/{project['id']}/sync").status_code == 202
