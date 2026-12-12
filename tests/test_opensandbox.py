import dataclasses
from uuid import uuid4

import httpx
import pytest
from asf_contracts.sandboxes import PROJECT_KEY
from asf_control_plane.pagination import InvalidCursorError
from asf_control_plane.resources.interface import ProjectRef
from asf_control_plane.resources.opensandbox import MANAGED_BY, OpenSandbox, SandboxServiceSettings
from asf_control_plane.sandbox_status import (
    SandboxServiceRejectedError,
    SandboxServiceUnavailableError,
)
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


def project(count: int) -> ProjectRef:
    return ProjectRef(id=uuid4(), slug="demo", harness_version="1.0.0", sandbox_count=count)


def test_ensure_creates_the_projects_sandboxes_tagged_and_never_expiring(
    service: OpenSandbox, api: FakeOpenSandbox
) -> None:
    ref = project(2)
    service.ensure_sandboxes(ref)
    assert len(api.sandboxes) == 2
    created = api.created[0]
    assert created["metadata"] == {PROJECT_KEY: str(ref.id), MANAGED_BY: "asf"}
    assert created["image"] == {"uri": "python:3.12-slim"}
    assert created["timeout"] is None
    assert created["resourceLimits"] == {"cpu": "500m", "memory": "1Gi"}
    assert {r.headers["OPEN-SANDBOX-API-KEY"] for r in api.requests} == {KEY}
    assert {r.headers["host"] for r in api.requests} == {"sandbox-api.example.com"}


def test_ensure_is_idempotent_and_matches_the_wanted_count(
    service: OpenSandbox, api: FakeOpenSandbox
) -> None:
    ref = project(3)
    service.ensure_sandboxes(ref)
    kept = set(api.sandboxes)
    service.ensure_sandboxes(ref)
    assert set(api.sandboxes) == kept
    oldest = min(api.sandboxes.values(), key=lambda s: s["createdAt"])["id"]
    service.ensure_sandboxes(dataclasses.replace(ref, sandbox_count=1))
    # The oldest is kept, the newest removed.
    assert set(api.sandboxes) == {oldest}


def test_failed_or_stopped_sandboxes_are_replaced(
    service: OpenSandbox, api: FakeOpenSandbox
) -> None:
    ref = project(1)
    failed = api.add_for(ref.id, state="Failed")
    service.ensure_sandboxes(ref)
    assert failed not in api.sandboxes
    assert len(api.sandboxes) == 1


def test_remove_deletes_only_the_projects_sandboxes(
    service: OpenSandbox, api: FakeOpenSandbox
) -> None:
    ref = project(0)
    other = api.add_for(uuid4())
    for _ in range(3):
        api.add_for(ref.id)
    service.remove_sandboxes(ref)
    assert set(api.sandboxes) == {other}


def test_sandboxes_are_listed_page_by_page(service: OpenSandbox, api: FakeOpenSandbox) -> None:
    ref = project(0)
    for state in ["Running", "Running", "Pending"]:
        api.add_for(ref.id, state)
    api.add_for(uuid4(), "Failed")
    first, cursor = service.list_sandboxes(ref.id, 2, None)
    second, last = service.list_sandboxes(ref.id, 2, cursor)
    assert (cursor, last) == ("2", None)
    assert [s.phase for s in first + second] == ["ready", "ready", "starting"]
    assert {s.project_id for s in first} == {ref.id}
    assert [s.phase for s in service.list_sandboxes(None, 10, None)[0]][-1] == "failed"


@pytest.mark.parametrize("cursor", ["0", "abc", "-1"])
def test_a_malformed_cursor_is_rejected(service: OpenSandbox, cursor: str) -> None:
    with pytest.raises(InvalidCursorError):
        service.list_sandboxes(None, 10, cursor)


def test_a_failing_service_is_reported(service: OpenSandbox, api: FakeOpenSandbox) -> None:
    api.status = 500
    with pytest.raises(SandboxServiceRejectedError):
        service.ensure_sandboxes(project(1))

    def unreachable(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    down = OpenSandbox(SETTINGS, transport=httpx.MockTransport(unreachable))
    with pytest.raises(SandboxServiceUnavailableError):
        down.list_sandboxes(None, 10, None)
