import base64
import threading
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from asf_contracts.policies import POLICIES
from asf_control_plane import dependencies
from asf_control_plane.errors import (
    ControlPlaneError,
    SandboxServiceRejectedError,
    SandboxServiceUnavailableError,
)
from asf_control_plane.projects.reconciler import (
    FIRST_RETRY_SECONDS,
    MAX_RECHECKS_PER_PASS,
    MAX_RETRY_SECONDS,
    RECHECK_SECONDS,
    UNEXPECTED_ERROR,
    Reconciler,
    lead,
    retry_delay,
)
from asf_control_plane.resources.errors import (
    ResourcesConflictError,
    ResourcesNotStartingError,
    ResourcesRejectedError,
    ResourcesUnavailableError,
)
from asf_control_plane.resources.interface import ProjectRef, Resources, SandboxProvider
from asf_control_plane.sandbox_status import SandboxStatus
from asf_pagination.errors import InvalidCursorError
from conftest import DEMO, PROJECTS, Overrides, Start, control_plane_app, create_project, set_state
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from structlog.testing import capture_logs


class FakeResources:
    def __init__(self) -> None:
        self.slugs: set[str] = set()
        self.ensured: list[str] = []
        self.versions: dict[str, str] = {}
        self.agents: dict[str, list[str]] = {}
        self.permission_policies: dict[str, list[str]] = {}
        self.sandbox_counts: dict[str, int] = {}
        self.draft_timeouts: dict[str, int] = {}
        self.sandbox_error: ControlPlaneError | None = None
        # Every call to either side, in order.
        self.calls: list[str] = []
        self.removed: list[str] = []
        self.error: ControlPlaneError | None = None
        self.crash_on: str | None = None
        self.removal_finished = True
        self.running = True
        self.during_ensure: Callable[[], object] | None = None

    def ensure(self, project: ProjectRef) -> bool:
        self.calls.append("ensure")
        if self.during_ensure:
            self.during_ensure()
        if project.slug == self.crash_on:
            raise RuntimeError
        if self.error:
            raise self.error
        self.ensured.append(project.slug)
        self.slugs.add(project.slug)
        self.versions[project.slug] = project.harness_version
        self.agents[project.slug] = [a.name for a in project.agents]
        self.permission_policies[project.slug] = [p.name for p in project.permission_policies]
        self.draft_timeouts[project.slug] = project.settings.requirements_draft_timeout_minutes
        return self.running

    def remove(self, project: ProjectRef) -> bool:
        self.calls.append("remove")
        self.removed.append(project.slug)
        if self.error:
            raise self.error
        self.slugs.discard(project.slug)
        return self.removal_finished

    def ensure_sandboxes(self, project: ProjectRef) -> None:
        self.calls.append("sandboxes")
        if self.sandbox_error:
            raise self.sandbox_error
        self.sandbox_counts[project.slug] = project.sandbox_count


@pytest.fixture
def resources() -> FakeResources:
    return FakeResources()


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


def reconciler_pass(
    engine: Engine,
    resources: Resources,
    clock: Clock,
    sandboxes: SandboxProvider | None = None,
) -> Callable[[], None]:
    reconciler = Reconciler(engine, resources, sandboxes or FakeResources(), clock)

    def run() -> None:
        with engine.connect() as connection:
            reconciler.run_pass(connection)

    return run


@pytest.fixture
def reconcile(engine: Engine, resources: FakeResources, clock: Clock) -> Callable[[], None]:
    return reconciler_pass(engine, resources, clock, resources)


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
    engine: Engine, start: Start, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ASF_HARNESS_VERSION", "1.2.3")
    client = start(control_plane_app({dependencies.engine: lambda: engine}))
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
        "requirements_draft_timeout_minutes": 60,
        "harness_version": "1.2.3",
        "created_at": None,
        "updated_at": None,
    }
    assert client.get(response.headers["location"]).json() == project


def test_a_new_project_becomes_active_in_the_background(
    client: TestClient, resources: FakeResources, reconcile: Callable[[], None]
) -> None:
    project = create_project(client)
    assert resources.slugs == set()
    reconcile()
    assert resources.slugs == {"demo"}
    assert project_of(client, project)["state"] == "active"


def test_resources_are_set_up_at_the_projects_harness_version(
    engine: Engine,
    start: Start,
    resources: FakeResources,
    reconcile: Callable[[], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ASF_HARNESS_VERSION", "1.2.3")
    create_project(start(control_plane_app({dependencies.engine: lambda: engine})))
    reconcile()
    assert resources.versions == {"demo": "1.2.3"}


def test_a_project_waits_for_its_runtime_and_is_checked_again_next_pass(
    client: TestClient, resources: FakeResources, reconcile: Callable[[], None]
) -> None:
    project = create_project(client)
    resources.running = False
    reconcile()
    assert (project_of(client, project)["state"], project_of(client, project)["state_reason"]) == (
        "creating",
        None,
    )
    resources.running = True
    reconcile()
    assert project_of(client, project)["state"] == "active"


RESOURCE_FAILURES = [
    pytest.param(ResourcesRejectedError(), id="rejected"),
    pytest.param(ResourcesUnavailableError(), id="unavailable"),
    pytest.param(ResourcesConflictError(), id="name-taken"),
    pytest.param(ResourcesNotStartingError(), id="runtime-not-starting"),
]


@pytest.mark.parametrize("error", RESOURCE_FAILURES)
def test_a_failed_attempt_keeps_the_state_says_why_and_is_retried_later(
    client: TestClient,
    resources: FakeResources,
    reconcile: Callable[[], None],
    clock: Clock,
    error: ControlPlaneError,
) -> None:
    project = create_project(client)
    resources.error = error
    reconcile()
    failed = project_of(client, project)
    assert (failed["state"], failed["state_reason"]) == ("creating", error.detail)
    resources.error = None
    reconcile()
    assert project_of(client, project)["state"] == "creating"
    clock.now += FIRST_RETRY_SECONDS
    reconcile()
    recovered = project_of(client, project)
    assert (recovered["state"], recovered["state_reason"]) == ("active", None)


def test_a_settled_project_that_cant_be_repaired_stays_settled_with_a_reason(
    client: TestClient, resources: FakeResources, reconcile: Callable[[], None], clock: Clock
) -> None:
    project = create_project(client)
    reconcile()
    resources.error = ResourcesUnavailableError()
    clock.now += RECHECK_SECONDS
    reconcile()
    warned = project_of(client, project)
    assert (warned["state"], warned["state_reason"]) == ("active", resources.error.detail)
    resources.error = None
    clock.now += FIRST_RETRY_SECONDS
    reconcile()
    assert project_of(client, project)["state_reason"] is None


@pytest.mark.parametrize(
    ("failures", "seconds"),
    [
        pytest.param(1, 30, id="first"),
        pytest.param(2, 60, id="doubles"),
        pytest.param(4, 240, id="keeps-doubling"),
        pytest.param(5, 300, id="capped"),
        pytest.param(10_000, 300, id="stays-capped"),
    ],
)
def test_retries_back_off_exponentially(failures: int, seconds: int) -> None:
    assert retry_delay(failures) == seconds


def test_a_repeated_failure_is_logged_once(
    client: TestClient, resources: FakeResources, reconcile: Callable[[], None], clock: Clock
) -> None:
    create_project(client)
    resources.error = ResourcesUnavailableError()
    with capture_logs() as logs:
        for _ in range(3):
            reconcile()
            clock.now += MAX_RETRY_SECONDS
    assert [log["event"] for log in logs].count("project_sync_failed") == 1


def test_an_unexpected_error_does_not_stop_the_reconciler(
    client: TestClient, resources: FakeResources, reconcile: Callable[[], None]
) -> None:
    broken = create_project(client, slug="broken")
    create_project(client, slug="fine")
    resources.crash_on = "broken"
    reconcile()
    assert resources.slugs == {"fine"}
    broken = project_of(client, broken)
    assert (broken["state"], broken["state_reason"]) == ("creating", UNEXPECTED_ERROR)


def test_the_reconciler_never_changes_when_a_project_was_last_updated(
    client: TestClient, reconcile: Callable[[], None], clock: Clock
) -> None:
    project = create_project(client)
    reconcile()
    clock.now += RECHECK_SECONDS
    reconcile()
    assert project_of(client, project)["updated_at"] == project["updated_at"]


def test_requests_dont_wait_while_a_project_is_being_synced(
    client: TestClient, engine: Engine, resources: FakeResources, reconcile: Callable[[], None]
) -> None:
    project = create_project(client)

    def lock_without_waiting() -> None:
        with engine.begin() as connection:
            connection.execute(text("SELECT id FROM projects FOR UPDATE NOWAIT"))

    resources.during_ensure = lock_without_waiting
    reconcile()
    assert project_of(client, project)["state"] == "active"


def test_a_result_for_a_state_changed_meanwhile_is_discarded(
    client: TestClient, resources: FakeResources, reconcile: Callable[[], None]
) -> None:
    project = create_project(client)
    resources.during_ensure = lambda: run_action(client, project, "delete")
    reconcile()
    assert project_of(client, project)["state"] == "deleting"
    resources.during_ensure = None
    reconcile()
    assert project_of(client, project)["state"] == "deleted"
    assert resources.slugs == set()


def test_new_work_goes_first_and_rechecks_per_pass_are_bounded(
    client: TestClient, resources: FakeResources, reconcile: Callable[[], None], clock: Clock
) -> None:
    for i in range(MAX_RECHECKS_PER_PASS + 2):
        create_project(client, slug=f"p{i}")
    reconcile()
    clock.now += RECHECK_SECONDS
    create_project(client, slug="new")
    resources.ensured.clear()
    reconcile()
    assert resources.ensured[0] == "new"
    assert len(resources.ensured) == 1 + MAX_RECHECKS_PER_PASS
    resources.ensured.clear()
    reconcile()
    assert len(resources.ensured) == 2


def test_never_checked_projects_are_rechecked_before_checked_ones(
    client: TestClient,
    engine: Engine,
    resources: FakeResources,
    reconcile: Callable[[], None],
    clock: Clock,
) -> None:
    for i in range(MAX_RECHECKS_PER_PASS):
        create_project(client, slug=f"old{i}")
    reconcile()
    # A project that is already active, as after a restart or an upgrade, has never been checked.
    set_state(engine, create_project(client, slug="unchecked")["id"], "active")
    clock.now += RECHECK_SECONDS
    resources.ensured.clear()
    reconcile()
    assert resources.ensured[0] == "unchecked"
    assert len(resources.ensured) == MAX_RECHECKS_PER_PASS


def test_only_one_reconciler_runs_at_a_time(engine: Engine) -> None:
    with lead(engine) as leader, lead(engine) as standby:
        assert (leader is not None, standby) == (True, None)
    with lead(engine) as next_leader:
        assert next_leader is not None


def test_the_reconciler_thread_syncs_and_stops(
    client: TestClient, engine: Engine, resources: FakeResources
) -> None:
    project = create_project(client)
    reconciler = Reconciler(engine, resources, resources)
    reconciler.start()
    deadline = time.monotonic() + 5
    while project_of(client, project)["state"] != "active" and time.monotonic() < deadline:
        time.sleep(0.05)
    reconciler.stop()
    assert project_of(client, project)["state"] == "active"
    assert not any(thread.name == "reconciler" for thread in threading.enumerate())


def test_create_rejects_a_taken_slug(client: TestClient) -> None:
    create_project(client)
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
        pytest.param(
            "POST",
            "",
            {**DEMO, "requirements_draft_timeout_minutes": 4},
            "requirements_draft_timeout_minutes",
            id="draft-timeout-too-short",
        ),
        pytest.param(
            "PATCH",
            "/{id}",
            {"requirements_draft_timeout_minutes": 1441},
            "requirements_draft_timeout_minutes",
            id="draft-timeout-too-long",
        ),
        pytest.param("PATCH", "/{id}", {"slug": "other"}, "slug", id="slug-is-immutable"),
        pytest.param("GET", "/not-a-uuid", None, "project_id", id="bad-uuid"),
        pytest.param("GET", "?limit=0", None, "limit", id="limit-zero"),
    ],
)
def test_invalid_input_is_422(
    client: TestClient, method: str, path: str, body: dict[str, Any] | None, field: str
) -> None:
    project = create_project(client, slug="existing")
    response = client.request(method, PROJECTS + path.format(id=project["id"]), json=body)
    assert response.status_code == 422
    assert [error["loc"][-1] for error in response.json()["errors"]] == [field]


def test_list_pages_newest_first(client: TestClient) -> None:
    slugs = [create_project(client, slug=f"p{i}")["slug"] for i in range(3)]
    first = client.get(PROJECTS, params={"limit": 2}).json()
    second = client.get(PROJECTS, params={"limit": 2, "cursor": first["next_cursor"]}).json()
    assert [p["slug"] for p in first["items"] + second["items"]] == slugs[::-1]
    assert second["next_cursor"] is None


def test_list_omits_projects_being_deleted_or_deleted(client: TestClient, engine: Engine) -> None:
    set_state(engine, create_project(client, slug="deleting")["id"], "deleting")
    set_state(engine, create_project(client, slug="deleted")["id"], "deleted")
    create_project(client, slug="kept")
    assert [p["slug"] for p in client.get(PROJECTS).json()["items"]] == ["kept"]


def test_list_breaks_creation_time_ties_by_id(client: TestClient, engine: Engine) -> None:
    ids = [create_project(client, slug=f"p{i}")["id"] for i in range(3)]
    with engine.begin() as connection:
        connection.execute(text("UPDATE projects SET created_at = now()"))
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
    create_project(client)
    response = client.get(PROJECTS, params={"cursor": cursor})
    assert response.status_code == 400
    assert response.json()["detail"] == "The cursor is invalid."


def test_update_changes_only_the_fields_sent(client: TestClient) -> None:
    project = create_project(client, description="Before")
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
    client: TestClient, reconcile: Callable[[], None], steps: list[str], settled: str
) -> None:
    project = create_project(client)
    reconcile()
    for step in steps:
        code, moved = run_action(client, project, step)
        assert (code, moved["state"]) == (200, TRANSITIONS[step])
        reconcile()
    assert project_of(client, project)["state"] == settled


def test_a_project_being_created_can_be_deleted(
    client: TestClient, reconcile: Callable[[], None]
) -> None:
    project = create_project(client)
    assert run_action(client, project, "delete")[1]["state"] == "deleting"
    reconcile()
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
    client: TestClient, reconcile: Callable[[], None], steps: list[str], detail: str
) -> None:
    project = create_project(client)
    *before, last = steps
    for step in before:
        if step == "settle":
            reconcile()
        else:
            assert run_action(client, project, step)[0] == 200
    code, body = run_action(client, project, last)
    assert (code, body["detail"]) == (409, detail)


def test_delete_settles_only_once_everything_is_gone_and_keeps_the_slug_taken(
    client: TestClient, resources: FakeResources, reconcile: Callable[[], None]
) -> None:
    project = create_project(client)
    reconcile()
    run_action(client, project, "delete")
    resources.removal_finished = False
    reconcile()
    assert project_of(client, project)["state"] == "deleting"
    resources.removal_finished = True
    reconcile()
    assert project_of(client, project)["state"] == "deleted"
    assert client.post(PROJECTS, json=DEMO).status_code == 409


def test_a_deleted_project_is_rechecked_and_leftovers_are_removed(
    client: TestClient, resources: FakeResources, reconcile: Callable[[], None], clock: Clock
) -> None:
    project = create_project(client)
    run_action(client, project, "delete")
    reconcile()
    resources.slugs.add("demo")
    clock.now += RECHECK_SECONDS
    reconcile()
    assert resources.removed == ["demo", "demo"]
    assert resources.slugs == set()
    assert project_of(client, project)["state"] == "deleted"


def test_a_failure_reason_clears_once_removal_is_under_way(
    client: TestClient, resources: FakeResources, reconcile: Callable[[], None], clock: Clock
) -> None:
    project = create_project(client)
    run_action(client, project, "delete")
    resources.error = ResourcesUnavailableError()
    reconcile()
    resources.error = None
    resources.removal_finished = False
    clock.now += FIRST_RETRY_SECONDS
    reconcile()
    removing = project_of(client, project)
    assert (removing["state"], removing["state_reason"]) == ("deleting", None)


def test_agent_changes_reach_the_runtime_on_the_next_pass_not_the_next_recheck(
    client: TestClient, resources: FakeResources, reconcile: Callable[[], None]
) -> None:
    project = create_project(client)
    reconcile()
    assert resources.permission_policies["demo"] == [policy.name for policy in POLICIES]
    agents = f"{PROJECTS}/{project['id']}/agents"
    added = client.post(agents, json={"agent_key": "greeting", "name": "b"}).json()
    client.post(agents, json={"agent_key": "greeting", "name": "a"})
    reconcile()
    assert resources.agents == {"demo": ["a", "b"]}
    client.delete(f"{agents}/{added['id']}")
    reconcile()
    assert resources.agents == {"demo": ["a"]}
    ensured = len(resources.ensured)
    reconcile()
    assert len(resources.ensured) == ensured


def test_an_agent_without_a_definition_is_skipped_without_blocking_other_projects(
    client: TestClient, engine: Engine, resources: FakeResources, reconcile: Callable[[], None]
) -> None:
    broken = create_project(client)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO project_agents (id, project_id, agent_key, name) "
                "VALUES (gen_random_uuid(), :project_id, 'retired', 'old')"
            ),
            {"project_id": broken["id"]},
        )
    other = create_project(client, slug="other")
    with capture_logs() as logs:
        reconcile()
    assert project_of(client, other)["state"] == "active"
    assert project_of(client, broken)["state"] == "active"
    assert resources.agents["demo"] == []
    assert "agent_definition_missing" in [line["event"] for line in logs]


def test_a_failing_project_with_agents_still_backs_off(
    client: TestClient, resources: FakeResources, reconcile: Callable[[], None]
) -> None:
    project = create_project(client)
    reconcile()
    client.post(f"{PROJECTS}/{project['id']}/agents", json={"agent_key": "greeting"})
    resources.error = ResourcesUnavailableError()
    reconcile()
    reconcile()
    assert project_of(client, project)["state_reason"] == ResourcesUnavailableError.detail
    resources.error = None
    ensured = len(resources.ensured)
    reconcile()
    assert len(resources.ensured) == ensured


def test_active_projects_get_their_sandboxes_and_lose_them_on_stop_and_delete(
    client: TestClient, resources: FakeResources, reconcile: Callable[[], None]
) -> None:
    project = create_project(client, max_sandboxes=2)
    url = f"{PROJECTS}/{project['id']}"
    reconcile()
    assert resources.sandbox_counts == {"demo": 2}
    client.patch(url, json={"max_sandboxes": 3})
    reconcile()
    assert resources.sandbox_counts == {"demo": 3}
    client.post(f"{url}/stop")
    reconcile()
    assert resources.sandbox_counts == {"demo": 0}
    client.post(f"{url}/start")
    reconcile()
    assert resources.sandbox_counts == {"demo": 3}
    resources.calls.clear()
    client.delete(url)
    reconcile()
    # Sandboxes go before the namespace: they live outside it.
    assert (resources.sandbox_counts, resources.calls) == ({"demo": 0}, ["sandboxes", "remove"])


def test_a_changed_draft_timeout_reaches_the_runtime(
    client: TestClient, resources: FakeResources, reconcile: Callable[[], None]
) -> None:
    project = create_project(client, requirements_draft_timeout_minutes=30)
    reconcile()
    assert resources.draft_timeouts == {"demo": 30}
    response = client.patch(
        f"{PROJECTS}/{project['id']}", json={"requirements_draft_timeout_minutes": 90}
    )
    assert response.json()["requirements_draft_timeout_minutes"] == 90
    reconcile()
    assert resources.draft_timeouts == {"demo": 90}


def test_a_sandbox_service_failure_shows_but_keeps_the_projects_own_resources_in_line(
    client: TestClient, resources: FakeResources, reconcile: Callable[[], None]
) -> None:
    project = create_project(client)
    resources.sandbox_error = SandboxServiceUnavailableError()
    reconcile()
    failed = project_of(client, project)
    assert (failed["state"], failed["state_reason"]) == (
        "creating",
        SandboxServiceUnavailableError.detail,
    )
    assert resources.calls == ["ensure", "sandboxes"]
    resources.sandbox_error = None
    reconcile()
    assert project_of(client, project)["state"] == "creating"


def test_a_project_whose_resources_fail_gets_no_sandboxes(
    client: TestClient, resources: FakeResources, reconcile: Callable[[], None]
) -> None:
    create_project(client)
    resources.error = ResourcesConflictError()
    reconcile()
    assert (resources.calls, resources.sandbox_counts) == (["ensure"], {})


def test_a_delete_keeps_the_namespace_while_its_sandboxes_cant_be_removed(
    client: TestClient, resources: FakeResources, reconcile: Callable[[], None]
) -> None:
    project = create_project(client)
    reconcile()
    client.delete(f"{PROJECTS}/{project['id']}")
    resources.sandbox_error = SandboxServiceRejectedError()
    reconcile()
    assert resources.removed == []
    assert project_of(client, project)["state_reason"] == SandboxServiceRejectedError.detail


class FakeSandboxReader:
    def __init__(self) -> None:
        self.listed: list[tuple[UUID | None, int, str | None]] = []
        self.error: ControlPlaneError | None = None

    def list_sandboxes(
        self, project_id: UUID | None, limit: int, cursor: str | None
    ) -> tuple[list[SandboxStatus], str | None]:
        self.listed.append((project_id, limit, cursor))
        if self.error:
            raise self.error
        status = SandboxStatus(
            project_id=project_id or uuid4(),
            id="6cbe5d2f-18e0-432d-acc5-78a844597e39",
            phase="ready",
            created_at=datetime.fromisoformat("2026-12-11T10:00:00Z"),
        )
        return [status], "2"


@pytest.fixture
def reader() -> FakeSandboxReader:
    return FakeSandboxReader()


@pytest.fixture
def overrides(reader: FakeSandboxReader) -> Overrides:
    return {dependencies.sandbox_service: lambda: reader}


def test_a_projects_sandboxes_are_read_live(client: TestClient, reader: FakeSandboxReader) -> None:
    project = create_project(client)
    response = client.get(
        f"{PROJECTS}/{project['id']}/sandboxes", params={"limit": 5, "cursor": "c"}
    )
    assert response.json() == {
        "items": [
            {
                "project_id": project["id"],
                "id": "6cbe5d2f-18e0-432d-acc5-78a844597e39",
                "phase": "ready",
                "created_at": "2026-12-11T10:00:00Z",
            }
        ],
        "next_cursor": "2",
    }
    assert reader.listed == [(UUID(project["id"]), 5, "c")]


def test_every_projects_sandboxes_are_listed_for_admins(
    client: TestClient, reader: FakeSandboxReader
) -> None:
    assert len(client.get("/api/v1/admin/sandboxes").json()["items"]) == 1
    assert reader.listed == [(None, 20, None)]


def test_sandboxes_of_an_unknown_project_are_404(
    client: TestClient, reader: FakeSandboxReader
) -> None:
    response = client.get(f"{PROJECTS}/{uuid4()}/sandboxes")
    assert (response.status_code, reader.listed) == (404, [])


@pytest.mark.parametrize(
    ("error", "status"),
    [
        pytest.param(SandboxServiceRejectedError(), 502, id="502"),
        pytest.param(SandboxServiceUnavailableError(), 503, id="503"),
        pytest.param(InvalidCursorError(), 400, id="400"),
    ],
)
@pytest.mark.parametrize(
    "admin", [pytest.param(True, id="admin"), pytest.param(False, id="project")]
)
def test_unreadable_sandboxes_are_reported(
    client: TestClient,
    reader: FakeSandboxReader,
    error: ControlPlaneError,
    status: int,
    admin: bool,
) -> None:
    reader.error = error
    url = (
        "/api/v1/admin/sandboxes"
        if admin
        else f"{PROJECTS}/{create_project(client)['id']}/sandboxes"
    )
    response = client.get(url)
    assert (response.status_code, response.json()["detail"]) == (status, error.detail)
