import dataclasses
from uuid import uuid4

import httpx
import pytest
from asf_contracts.project import ProjectSettings
from asf_contracts.sandboxes import PROJECT_KEY
from asf_control_plane.errors import (
    SandboxServiceRejectedError,
    SandboxServiceUnavailableError,
)
from asf_control_plane.resources.interface import ProjectRef
from asf_control_plane.resources.opensandbox import MANAGED_BY, OpenSandbox, SandboxServiceSettings
from asf_pagination.errors import InvalidCursorError
from opensandbox_fake import FakeOpenSandbox

KEY = uuid4().hex
SETTINGS = SandboxServiceSettings.model_validate(
    {"api_url": "http://sandbox-api.test", "api_key": KEY, "api_host": "sandbox-api.example.com"}
)


@pytest.fixture
def api() -> FakeOpenSandbox:
    return FakeOpenSandbox()


@pytest.fixture
def service(api: FakeOpenSandbox) -> OpenSandbox:
    return OpenSandbox(SETTINGS, transport=httpx.MockTransport(api.handle))


PROJECT_SETTINGS = ProjectSettings(requirements_draft_timeout_minutes=60)


def project(count: int) -> ProjectRef:
    return ProjectRef(
        id=uuid4(),
        slug="demo",
        harness_version="1.0.0",
        agents=(),
        permission_policies=(),
        settings=PROJECT_SETTINGS,
        sandbox_count=count,
    )


def test_ensure_creates_the_projects_sandboxes_tagged_and_never_expiring(
    service: OpenSandbox, api: FakeOpenSandbox
) -> None:
    ref = project(2)
    service.ensure_sandboxes(ref)
    assert len(api.live()) == 2
    created = api.created[0]
    assert created["metadata"] == {PROJECT_KEY: str(ref.id), MANAGED_BY: "asf"}
    assert created["image"] == {"uri": "python:3.12"}
    assert created["timeout"] is None
    assert created["resourceLimits"] == {"cpu": "500m", "memory": "1Gi"}
    assert {r.headers["OPEN-SANDBOX-API-KEY"] for r in api.requests} == {KEY}
    assert {r.headers["host"] for r in api.requests} == {"sandbox-api.example.com"}


def test_ensure_is_idempotent_and_keeps_the_oldest(
    service: OpenSandbox, api: FakeOpenSandbox
) -> None:
    ref = project(3)
    service.ensure_sandboxes(ref)
    kept = api.live()
    service.ensure_sandboxes(ref)
    assert api.live() == kept
    oldest = min(kept, key=lambda i: api.sandboxes[i]["createdAt"])
    service.ensure_sandboxes(dataclasses.replace(ref, sandbox_count=1))
    assert api.live() == {oldest}


def test_sandboxes_still_stopping_are_neither_counted_nor_killed_again(
    service: OpenSandbox, api: FakeOpenSandbox
) -> None:
    ref = project(1)
    service.ensure_sandboxes(dataclasses.replace(ref, sandbox_count=2))
    service.ensure_sandboxes(ref)
    deletes = [r for r in api.requests if r.method == "DELETE"]
    service.ensure_sandboxes(ref)
    assert len(api.live()) == 1
    assert [r for r in api.requests if r.method == "DELETE"] == deletes


def test_failed_sandboxes_are_replaced_and_ones_already_gone_are_fine(
    api: FakeOpenSandbox,
) -> None:
    ref = project(1)
    failed = api.add_for(ref.id, state="Failed")
    gone = api.add_for(ref.id, state="Paused")
    real = api.handle

    def vanished(request: httpx.Request) -> httpx.Response:
        if request.method == "DELETE" and request.url.path.endswith(gone):
            return httpx.Response(404, json={"code": "NOT_FOUND", "message": "gone"})
        return real(request)

    OpenSandbox(SETTINGS, transport=httpx.MockTransport(vanished)).ensure_sandboxes(ref)
    assert api.sandboxes[failed]["status"]["state"] == "Stopping"
    assert len(api.live() - {gone}) == 1


def test_no_sandboxes_wanted_removes_only_the_projects_own(
    service: OpenSandbox, api: FakeOpenSandbox
) -> None:
    ref = project(0)
    other = api.add_for(uuid4())
    for _ in range(3):
        api.add_for(ref.id)
    # Even when the service ignores the filter, another project's sandbox is left alone.
    api.ignore_filter = True
    service.ensure_sandboxes(ref)
    assert api.live() == {other}


def test_sandboxes_are_listed_newest_first_page_by_page(
    service: OpenSandbox, api: FakeOpenSandbox
) -> None:
    ref = project(0)
    for state in ["Running", "Running", "Pending"]:
        api.add_for(ref.id, state)
    first, cursor = service.list_sandboxes(ref.id, 2, None)
    second, last = service.list_sandboxes(ref.id, 2, cursor)
    assert (cursor, last) == ("2", None)
    assert [s.phase for s in first + second] == ["starting", "ready", "ready"]
    assert {s.project_id for s in first + second} == {ref.id}


def test_the_admin_list_skips_sandboxes_without_a_valid_project(
    service: OpenSandbox, api: FakeOpenSandbox
) -> None:
    api.add_for(uuid4(), "Failed")
    api.add({MANAGED_BY: "asf"})
    api.add({MANAGED_BY: "asf", PROJECT_KEY: "not-a-uuid"})
    assert [s.phase for s in service.list_sandboxes(None, 10, None)[0]] == ["failed"]


@pytest.mark.parametrize(
    "cursor",
    [
        pytest.param("0", id="zero"),
        pytest.param("abc", id="not-a-number"),
        pytest.param("-1", id="negative"),
        pytest.param("²", id="non-ascii-digit"),
    ],
)
def test_a_malformed_cursor_is_rejected(service: OpenSandbox, cursor: str) -> None:
    with pytest.raises(InvalidCursorError):
        service.list_sandboxes(None, 10, cursor)


def test_a_rejecting_service_is_reported(service: OpenSandbox, api: FakeOpenSandbox) -> None:
    api.status = 500
    with pytest.raises(SandboxServiceRejectedError):
        service.ensure_sandboxes(project(1))


@pytest.mark.parametrize(
    "failure",
    [
        pytest.param(httpx.ConnectError, id="unreachable"),
        pytest.param(httpx.ReadTimeout, id="silent"),
    ],
)
def test_an_unreachable_or_silent_service_is_unavailable(
    failure: type[httpx.TransportError],
) -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise failure("refused", request=request)

    down = OpenSandbox(SETTINGS, transport=httpx.MockTransport(fail))
    with pytest.raises(SandboxServiceUnavailableError):
        down.list_sandboxes(None, 10, None)
