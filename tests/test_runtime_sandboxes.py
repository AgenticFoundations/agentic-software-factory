import asyncio
from contextlib import AbstractAsyncContextManager
from typing import Any
from uuid import uuid4

import httpx
import httpx2
import pytest
from asf_project_runtime.api import dependencies
from asf_project_runtime.main import create_app
from asf_project_runtime.sandboxes import opensandbox
from asf_project_runtime.sandboxes.base import MAX_OUTPUT, SandboxWorkspace
from asf_project_runtime.sandboxes.errors import (
    ProjectHasNoReadySandboxError,
    SandboxesNotSetUpError,
    SandboxNotReadyError,
    UnknownSandboxError,
)
from asf_project_runtime.sandboxes.opensandbox import OpenSandboxRunner
from asf_project_runtime.settings import SandboxServiceSettings
from conftest import Start, project_runtime_app
from fastapi import FastAPI
from fastapi.testclient import TestClient
from opensandbox_fake import DONE, FakeOpenSandbox
from pydantic_ai_harness.opensandbox_sandbox import OpenSandboxBackend

RUN = "/public/run"
NOT_READY = (409, "The sandbox isn't ready yet.")
PROJECT_ID = uuid4()
KEY = uuid4().hex
SETTINGS = SandboxServiceSettings.model_validate(
    {"api_url": "http://sandbox-api.test", "api_key": KEY, "ASF_PROJECT_ID": str(PROJECT_ID)}
)


def stdout(text: str) -> dict[str, Any]:
    return {"type": "stdout", "text": text}


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    # The lifespan builds the model and the sandbox runner at startup, so every test needs the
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


def runtime_for(
    transport: httpx.AsyncBaseTransport, settings: SandboxServiceSettings = SETTINGS
) -> FastAPI:
    return project_runtime_app(
        {dependencies.sandbox_runner: lambda: OpenSandboxRunner(settings, transport)}
    )


def run(runtime: TestClient, **body: str | int) -> httpx2.Response:
    return runtime.post(RUN, json={"command": "echo hello", **body})


@pytest.fixture
def api() -> FakeOpenSandbox:
    return FakeOpenSandbox()


@pytest.fixture
def owned(api: FakeOpenSandbox) -> list[str]:
    """The project's sandboxes, oldest first, next to another project's."""
    mine = [api.add_for(PROJECT_ID), api.add_for(PROJECT_ID)]
    api.add_for(uuid4())
    return mine


def test_a_command_runs_in_the_projects_oldest_sandbox(
    api: FakeOpenSandbox, owned: list[str], start: Start
) -> None:
    api.command_events = [{"type": "init"}, stdout("hello\n"), DONE]
    runtime = start(runtime_for(httpx.MockTransport(api.handle)))
    assert run(runtime).json() == {
        "sandbox_id": owned[0],
        "timed_out": False,
        "exit_code": 0,
        "stdout": "hello\n",
        "stderr": "",
    }
    assert (api.commands[0]["command"], api.commands[0]["timeout"]) == ("echo hello", 60_000)
    assert {r.headers["OPEN-SANDBOX-API-KEY"] for r in api.requests} == {KEY}


def test_a_named_sandbox_of_the_project_is_used(
    api: FakeOpenSandbox, owned: list[str], start: Start
) -> None:
    runtime = start(runtime_for(httpx.MockTransport(api.handle)))
    assert run(runtime, sandbox_id=owned[1]).json()["sandbox_id"] == owned[1]


def test_sandboxes_not_ready_are_skipped_or_reported(
    api: FakeOpenSandbox, owned: list[str], start: Start
) -> None:
    starting = api.add_for(PROJECT_ID, state="Pending")
    runtime = start(runtime_for(httpx.MockTransport(api.handle)))
    assert run(runtime).json()["sandbox_id"] == owned[0]
    response = run(runtime, sandbox_id=starting)
    assert (response.status_code, response.json()["detail"]) == NOT_READY


def test_another_projects_sandbox_stays_out_of_reach_even_if_the_filter_is_dropped(
    api: FakeOpenSandbox, owned: list[str], start: Start
) -> None:
    api.ignore_filter = True
    others = [s for s in api.sandboxes if s not in owned]
    runtime = start(runtime_for(httpx.MockTransport(api.handle)))
    assert run(runtime, sandbox_id=others[0]).status_code == 404
    assert run(runtime).json()["sandbox_id"] == owned[0]


def test_another_projects_or_an_unknown_sandbox_is_404(
    api: FakeOpenSandbox, owned: list[str], start: Start
) -> None:
    others = [s for s in api.sandboxes if s not in owned]
    runtime = start(runtime_for(httpx.MockTransport(api.handle)))
    for sandbox in [*others, "unknown"]:
        assert run(runtime, sandbox_id=sandbox).status_code == 404


@pytest.mark.usefixtures("owned")
def test_a_failing_command_reports_its_exit_code_and_both_streams(
    api: FakeOpenSandbox, start: Start
) -> None:
    error = {
        "type": "error",
        "error": {"ename": "CommandExecError", "evalue": "3", "exit_code": 3},
    }
    api.command_events = [stdout("out\n"), {"type": "stderr", "text": "err\n"}, error]
    runtime = start(runtime_for(httpx.MockTransport(api.handle)))
    body = run(runtime).json()
    assert (body["exit_code"], body["stdout"], body["stderr"], body["timed_out"]) == (
        3,
        "out\n",
        "err\n",
        False,
    )


@pytest.mark.usefixtures("owned")
def test_a_timed_out_command_keeps_what_it_printed(api: FakeOpenSandbox, start: Start) -> None:
    timeout = {"type": "error", "error": {"ename": "CommandTimeout", "evalue": "-1"}}
    api.command_events = [stdout("partial\n"), timeout]
    runtime = start(runtime_for(httpx.MockTransport(api.handle)))
    body = run(runtime, timeout_seconds=1).json()
    assert (body["timed_out"], body["exit_code"], body["stdout"]) == (True, None, "partial\n")


@pytest.mark.usefixtures("owned")
def test_long_output_is_cut(api: FakeOpenSandbox, start: Start) -> None:
    api.command_events = [stdout("a" * 50_000), stdout("b" * 50_000), DONE]
    runtime = start(runtime_for(httpx.MockTransport(api.handle)))
    assert len(run(runtime).json()["stdout"]) == MAX_OUTPUT


@pytest.mark.usefixtures("owned")
def test_a_command_that_never_ran_is_502(api: FakeOpenSandbox, start: Start) -> None:
    api.command_events = [{"type": "error", "error": {"ename": "CommandExecError", "evalue": "x"}}]
    runtime = start(runtime_for(httpx.MockTransport(api.handle)))
    response = run(runtime)
    assert (response.status_code, response.json()["detail"]) == (
        502,
        "The sandbox could not run the command.",
    )


def test_a_refusing_sandbox_service_is_502(api: FakeOpenSandbox, start: Start) -> None:
    api.status = 401
    runtime = start(runtime_for(httpx.MockTransport(api.handle)))
    response = run(runtime)
    assert (response.status_code, response.json()["detail"]) == (
        502,
        "The sandbox service rejected the request.",
    )


def test_a_sandbox_that_stops_before_it_is_reached_is_409(
    api: FakeOpenSandbox, owned: list[str], start: Start
) -> None:
    real = api.handle

    def stopped(request: httpx.Request) -> httpx.Response:
        if "/endpoints/" in request.url.path:
            api.sandboxes[owned[0]]["status"]["state"] = "Stopping"
        return real(request)

    response = start(runtime_for(httpx.MockTransport(stopped))).post(RUN, json={"command": "ls"})
    assert (response.status_code, response.json()["detail"]) == NOT_READY


@pytest.mark.usefixtures("owned")
def test_a_sandbox_that_never_answers_ping_is_409(
    api: FakeOpenSandbox, monkeypatch: pytest.MonkeyPatch, start: Start
) -> None:
    # The readiness budget is the connect timeout; shorten it so the test does not wait it out.
    monkeypatch.setattr(opensandbox, "GRACE_SECONDS", 0.05)
    real = api.handle

    def unhealthy(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/ping"):
            raise httpx.ReadTimeout("refused", request=request)
        return real(request)

    response = start(runtime_for(httpx.MockTransport(unhealthy))).post(RUN, json={"command": "ls"})
    assert (response.status_code, response.json()["detail"]) == NOT_READY


@pytest.mark.usefixtures("owned")
def test_a_sandbox_service_that_times_out_is_504(api: FakeOpenSandbox, start: Start) -> None:
    real = api.handle

    def slow(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/command"):
            raise httpx.ReadTimeout("refused", request=request)
        return real(request)

    assert run(start(runtime_for(httpx.MockTransport(slow)))).status_code == 504


def test_an_unreachable_sandbox_service_is_503(start: Start) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    assert run(start(runtime_for(httpx.MockTransport(refuse)))).status_code == 503


def test_a_silent_sandbox_service_is_504(monkeypatch: pytest.MonkeyPatch, start: Start) -> None:
    monkeypatch.setattr(opensandbox, "GRACE_SECONDS", 0)

    async def hang(_request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200)

    assert run(start(runtime_for(httpx.MockTransport(hang))), timeout_seconds=1).status_code == 504


def test_a_project_without_sandboxes_runs_nothing(start: Start) -> None:
    response = run(start(runtime_for(httpx.MockTransport(FakeOpenSandbox().handle))))
    assert (response.status_code, response.json()["detail"]) == (
        409,
        "The project has no sandboxes ready yet.",
    )


def test_a_runtime_without_sandbox_settings_says_so(start: Start) -> None:
    unset = SandboxServiceSettings.model_validate({})
    response = run(start(runtime_for(httpx.MockTransport(FakeOpenSandbox().handle), unset)))
    assert (response.status_code, response.json()["detail"]) == (
        503,
        "Sandboxes aren't set up for this runtime.",
    )


def test_the_composition_root_picks_the_implementation_and_starts_bare(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ASF_LLM_BASE_URL", "http://gateway.invalid/v1")
    monkeypatch.setenv("ASF_LLM_API_KEY", "test-key")
    assert isinstance(dependencies.sandbox_runner(), OpenSandboxRunner)
    # No sandbox settings anywhere: the runtime still starts and says so per request.
    with TestClient(create_app()) as client:
        response = client.post(RUN, json={"command": "echo hello"})
    assert (response.status_code, response.json()["detail"]) == (
        503,
        "Sandboxes aren't set up for this runtime.",
    )


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"command": ""}, id="empty"),
        pytest.param({"command": "ls", "timeout_seconds": 241}, id="timeout-too-long"),
        pytest.param({"command": "ls", "extra": 1}, id="unknown-field"),
    ],
)
def test_invalid_runs_are_422(body: dict[str, Any], start: Start) -> None:
    assert start(project_runtime_app()).post(RUN, json=body).status_code == 422


def workspace_of(
    api: FakeOpenSandbox, sandbox_id: str | None = None
) -> AbstractAsyncContextManager[SandboxWorkspace]:
    return OpenSandboxRunner(SETTINGS, httpx.MockTransport(api.handle)).workspace(sandbox_id)


async def test_a_workspace_is_the_projects_oldest_ready_sandbox(
    api: FakeOpenSandbox, owned: list[str]
) -> None:
    async with workspace_of(api) as ws:
        assert ws.sandbox_id == owned[0]
        assert isinstance(ws.backend, OpenSandboxBackend)


async def test_a_workspace_can_name_a_ready_sandbox(api: FakeOpenSandbox, owned: list[str]) -> None:
    async with workspace_of(api, owned[1]) as ws:
        assert ws.sandbox_id == owned[1]


async def test_a_workspace_refuses_a_sandbox_of_another_project(
    api: FakeOpenSandbox, owned: list[str]
) -> None:
    api.ignore_filter = True
    others = [s for s in api.sandboxes if s not in owned]
    with pytest.raises(UnknownSandboxError):
        async with workspace_of(api, others[0]):
            pass


@pytest.mark.usefixtures("owned")
async def test_a_workspace_refuses_an_unknown_sandbox_id(api: FakeOpenSandbox) -> None:
    with pytest.raises(UnknownSandboxError):
        async with workspace_of(api, "unknown"):
            pass


@pytest.mark.usefixtures("owned")
async def test_a_workspace_refuses_a_sandbox_that_is_not_running(api: FakeOpenSandbox) -> None:
    starting = api.add_for(PROJECT_ID, state="Pending")
    with pytest.raises(SandboxNotReadyError):
        async with workspace_of(api, starting):
            pass


async def test_a_workspace_of_a_project_without_ready_sandboxes_says_so(
    api: FakeOpenSandbox,
) -> None:
    api.add_for(uuid4())
    with pytest.raises(ProjectHasNoReadySandboxError):
        async with workspace_of(api):
            pass


@pytest.mark.usefixtures("owned")
async def test_a_workspace_without_sandbox_settings_says_so(api: FakeOpenSandbox) -> None:
    unset = SandboxServiceSettings.model_validate({})
    with pytest.raises(SandboxesNotSetUpError):
        async with OpenSandboxRunner(unset, httpx.MockTransport(api.handle)).workspace(None):
            pass


@pytest.mark.usefixtures("owned")
async def test_the_workspace_closes_its_backend_on_exit(
    api: FakeOpenSandbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    closed: list[Any] = []
    aclose = OpenSandboxBackend.aclose

    async def tracking(self: OpenSandboxBackend) -> None:
        closed.append(self)
        await aclose(self)

    monkeypatch.setattr(OpenSandboxBackend, "aclose", tracking)
    async with workspace_of(api) as ws:
        pass
    assert closed == [ws.backend]
