import asyncio
from collections.abc import Callable
from typing import Any
from uuid import uuid4

import httpx
import pytest
from asf_project_runtime.api import dependencies
from asf_project_runtime.main import create_app
from asf_project_runtime.sandboxes import opensandbox
from asf_project_runtime.sandboxes.errors import (
    ProjectHasNoReadySandboxError,
    SandboxesNotSetUpError,
    SandboxServiceRejectedError,
    SandboxServiceUnreachableError,
    SandboxStoppedAnsweringError,
    SandboxStoppedError,
)
from asf_project_runtime.sandboxes.opensandbox import OpenSandboxRunner, ProjectSandboxBackend
from asf_project_runtime.settings import SandboxServiceSettings
from fastapi.testclient import TestClient
from opensandbox.exceptions import SandboxApiException, SandboxConnectionException
from opensandbox_fake import FakeOpenSandbox
from pydantic_ai.workspaces import (
    Workspace,
    WorkspaceError,
    WorkspaceRef,
    WorkspaceTimeoutError,
    WorkspaceUnavailableError,
)
from pydantic_ai_harness.opensandbox_sandbox import OpenSandbox, OpenSandboxBackend

PROJECT_ID = uuid4()
KEY = uuid4().hex
SETTINGS = SandboxServiceSettings.model_validate(
    {"api_url": "http://sandbox-api.test", "api_key": KEY, "ASF_PROJECT_ID": str(PROJECT_ID)}
)
Handler = Any


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    # The lifespan builds the model and the sandbox runner at startup, so the app needs the
    # gateway environment and must not see sandbox settings from a developer's .env.
    monkeypatch.setenv("ASF_LLM_BASE_URL", "http://gateway.invalid/v1")
    monkeypatch.setenv("ASF_LLM_API_KEY", "test-key")
    for name in (
        "ASF_SANDBOX_API_URL",
        "ASF_SANDBOX_API_KEY",
        "ASF_SANDBOX_API_HOST",
        "ASF_PROJECT_ID",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def api() -> FakeOpenSandbox:
    return FakeOpenSandbox()


@pytest.fixture
def owned(api: FakeOpenSandbox) -> list[str]:
    """The project's sandboxes, oldest first, next to another project's."""
    mine = [api.add_for(PROJECT_ID), api.add_for(PROJECT_ID)]
    api.add_for(uuid4())
    return mine


def workspace_of(
    api: FakeOpenSandbox | Handler,
    last_used: str | None = None,
    settings: SandboxServiceSettings = SETTINGS,
) -> ProjectSandboxBackend:
    handle = api.handle if isinstance(api, FakeOpenSandbox) else api
    ref = WorkspaceRef(provider=opensandbox.PROVIDER, id=last_used) if last_used else None
    workspace = OpenSandboxRunner(settings, httpx.MockTransport(handle)).workspace(ref)
    assert workspace is not None
    return workspace


def sandbox_answers(monkeypatch: pytest.MonkeyPatch, answer: Callable[[], bool]) -> None:
    async def exists(_self: OpenSandboxBackend, _path: str) -> bool:
        return answer()

    monkeypatch.setattr(OpenSandboxBackend, "exists", exists)


@pytest.fixture
def reachable(monkeypatch: pytest.MonkeyPatch) -> None:
    """The picked sandbox answers; the fake service runs no commands."""
    sandbox_answers(monkeypatch, lambda: True)


async def picked(workspace: ProjectSandboxBackend) -> str | None:
    try:
        await Workspace(workspace).exists(".")
        return workspace.ref.id if workspace.ref else None
    finally:
        await workspace.aclose()


async def failure(workspace: ProjectSandboxBackend) -> WorkspaceError:
    try:
        with pytest.raises(WorkspaceError) as caught:
            await Workspace(workspace).exists(".")
        return caught.value
    finally:
        await workspace.aclose()


def fails_with(raised: BaseException) -> Callable[[], bool]:
    def answer() -> bool:
        raise raised

    return answer


def caused(error: Exception, cause: Exception) -> Exception:
    error.__cause__ = cause
    return error


@pytest.mark.usefixtures("reachable")
async def test_a_new_conversation_gets_the_projects_oldest_ready_sandbox(
    api: FakeOpenSandbox, owned: list[str]
) -> None:
    assert await picked(workspace_of(api)) == owned[0]
    assert {r.headers["OPEN-SANDBOX-API-KEY"] for r in api.requests} == {KEY}


@pytest.mark.usefixtures("owned")
async def test_the_sandbox_is_found_on_first_use_only(api: FakeOpenSandbox) -> None:
    workspace = workspace_of(api)
    assert await workspace.working_dir() == opensandbox.WORKING_DIR
    assert (workspace.ref, api.requests) == (None, [])


@pytest.mark.usefixtures("reachable")
async def test_a_conversation_continues_in_its_sandbox(
    api: FakeOpenSandbox, owned: list[str]
) -> None:
    assert await picked(workspace_of(api, owned[1])) == owned[1]


@pytest.mark.usefixtures("reachable")
async def test_a_conversation_whose_sandbox_is_gone_moves_to_a_ready_one(
    api: FakeOpenSandbox, owned: list[str]
) -> None:
    starting = api.add_for(PROJECT_ID, state="Pending")
    assert await picked(workspace_of(api, starting)) == owned[0]
    assert await picked(workspace_of(api, "gone")) == owned[0]


@pytest.mark.usefixtures("reachable")
async def test_another_projects_sandbox_stays_out_of_reach_even_if_the_filter_is_dropped(
    api: FakeOpenSandbox, owned: list[str]
) -> None:
    api.ignore_filter = True
    other = next(s for s in api.sandboxes if s not in owned)
    assert await picked(workspace_of(api, other)) == owned[0]


@pytest.mark.usefixtures("reachable")
async def test_the_oldest_ready_sandbox_is_found_past_the_first_page(
    api: FakeOpenSandbox, owned: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(opensandbox, "PAGE_SIZE", 1)
    assert await picked(workspace_of(api)) == owned[0]


def test_the_provider_name_is_the_harness_backends() -> None:
    sandbox = OpenSandbox(connection=None, working_dir=opensandbox.WORKING_DIR)
    ref = WorkspaceRef(provider=opensandbox.PROVIDER, id="sandbox")
    assert sandbox.backend(ref).ref == ref


def test_another_kind_of_environment_is_not_the_runners() -> None:
    runner = OpenSandboxRunner(SETTINGS)
    assert runner.workspace(WorkspaceRef(provider="local", id="/work")) is None


async def test_a_refusing_sandbox_service_is_rejected(api: FakeOpenSandbox) -> None:
    api.status = 401
    assert str(await failure(workspace_of(api))) == SandboxServiceRejectedError.detail


async def test_an_unreachable_sandbox_service_is_reported() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    assert str(await failure(workspace_of(refuse))) == SandboxServiceUnreachableError.detail


async def test_a_silent_sandbox_service_stopped_answering(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(opensandbox, "FIND_SECONDS", 0.05)

    async def hang(_request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200)

    assert str(await failure(workspace_of(hang))) == SandboxStoppedAnsweringError.detail


async def test_a_project_without_ready_sandboxes_has_none_ready(api: FakeOpenSandbox) -> None:
    api.add_for(PROJECT_ID, state="Pending")
    error = await failure(workspace_of(api))
    assert str(error) == ProjectHasNoReadySandboxError.detail


async def test_a_runtime_without_sandbox_settings_says_so() -> None:
    unset = SandboxServiceSettings.model_validate({})
    error = await failure(workspace_of(FakeOpenSandbox(), settings=unset))
    assert str(error) == SandboxesNotSetUpError.detail


def test_the_composition_root_picks_the_implementation_and_starts_bare() -> None:
    assert isinstance(dependencies.tool_registry().sandboxes, OpenSandboxRunner)
    with TestClient(create_app()) as client:
        assert client.get("/public/healthz").status_code == 200


@pytest.mark.usefixtures("owned", "reachable")
async def test_closing_the_workspace_closes_its_backend(
    api: FakeOpenSandbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    closed: list[Any] = []
    aclose = OpenSandboxBackend.aclose

    async def tracking(self: OpenSandboxBackend) -> None:
        closed.append(self.ref)
        await aclose(self)

    monkeypatch.setattr(OpenSandboxBackend, "aclose", tracking)
    workspace = workspace_of(api)
    await picked(workspace)
    assert closed == [workspace.ref]


@pytest.mark.usefixtures("owned")
@pytest.mark.parametrize(
    ("raised", "detail"),
    [
        pytest.param(WorkspaceUnavailableError("gone"), SandboxStoppedError.detail, id="stopped"),
        pytest.param(
            caused(WorkspaceUnavailableError("rejected"), SandboxApiException(status_code=401)),
            SandboxServiceRejectedError.detail,
            id="rejected-key",
        ),
        pytest.param(
            SandboxConnectionException("refused"),
            SandboxServiceUnreachableError.detail,
            id="service-down",
        ),
    ],
)
async def test_a_sandbox_failing_mid_turn_fails_only_that_call(
    api: FakeOpenSandbox, monkeypatch: pytest.MonkeyPatch, raised: Exception, detail: str
) -> None:
    sandbox_answers(monkeypatch, fails_with(raised))
    error = await failure(workspace_of(api))
    assert (type(error), str(error)) == (WorkspaceError, detail)


@pytest.mark.usefixtures("owned")
async def test_a_tools_own_workspace_error_passes_unchanged(
    api: FakeOpenSandbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    slow = WorkspaceTimeoutError("slow")
    sandbox_answers(monkeypatch, fails_with(slow))
    assert await failure(workspace_of(api)) is slow


@pytest.mark.usefixtures("owned")
async def test_the_call_after_a_sandbox_stops_uses_another(
    api: FakeOpenSandbox, owned: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    answers = iter([fails_with(WorkspaceUnavailableError("killed")), lambda: True])
    sandbox_answers(monkeypatch, lambda: next(answers)())
    workspace = workspace_of(api)
    try:
        with pytest.raises(WorkspaceError, match=SandboxStoppedError.detail):
            await Workspace(workspace).exists(".")
        api.sandboxes[owned[0]]["status"]["state"] = "Stopping"
        assert await Workspace(workspace).exists(".")
        assert workspace.ref == WorkspaceRef(provider=opensandbox.PROVIDER, id=owned[1])
    finally:
        await workspace.aclose()
