import asyncio
from typing import Any
from uuid import uuid4

import httpx
import httpx2
import pytest
from asf_project_runtime import sandboxes
from asf_project_runtime.main import create_app
from asf_project_runtime.sandboxes import (
    SandboxServiceSettings,
    get_sandbox_settings,
    get_sandbox_transport,
)
from fastapi.testclient import TestClient
from opensandbox_fake import DONE, FakeOpenSandbox

RUN = "/public/run"
PROJECT_ID = uuid4()
KEY = uuid4().hex
SETTINGS = SandboxServiceSettings.model_validate(
    {"api_url": "http://sandbox-api.test", "api_key": KEY, "ASF_PROJECT_ID": str(PROJECT_ID)}
)


def stdout(text: str) -> dict[str, Any]:
    return {"type": "stdout", "text": text}


def runtime_for(
    transport: httpx.AsyncBaseTransport, settings: SandboxServiceSettings = SETTINGS
) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_sandbox_settings] = lambda: settings
    app.dependency_overrides[get_sandbox_transport] = lambda: transport
    return TestClient(app)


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


@pytest.fixture
def runtime(api: FakeOpenSandbox, owned: list[str]) -> TestClient:
    assert owned
    return runtime_for(httpx.MockTransport(api.handle))


def test_a_command_runs_in_the_projects_oldest_sandbox(
    runtime: TestClient, api: FakeOpenSandbox, owned: list[str]
) -> None:
    api.command_events = [{"type": "init"}, stdout("hello\n"), DONE]
    assert run(runtime).json() == {
        "sandbox": owned[0],
        "timed_out": False,
        "exit_code": 0,
        "stdout": "hello\n",
        "stderr": "",
    }
    assert (api.commands[0]["command"], api.commands[0]["timeout"]) == ("echo hello", 60_000)
    assert {r.headers["OPEN-SANDBOX-API-KEY"] for r in api.requests} == {KEY}


def test_a_named_sandbox_of_the_project_is_used(runtime: TestClient, owned: list[str]) -> None:
    assert run(runtime, sandbox=owned[1]).json()["sandbox"] == owned[1]


def test_another_projects_or_an_unknown_sandbox_is_404(
    runtime: TestClient, api: FakeOpenSandbox, owned: list[str]
) -> None:
    others = [s for s in api.sandboxes if s not in owned]
    for sandbox in [*others, "unknown"]:
        assert run(runtime, sandbox=sandbox).status_code == 404


def test_a_failing_command_reports_its_exit_code_and_both_streams(
    runtime: TestClient, api: FakeOpenSandbox
) -> None:
    error = {"type": "error", "error": {"ename": "CommandExecError", "evalue": "3", "exit_code": 3}}
    api.command_events = [stdout("out\n"), {"type": "stderr", "text": "err\n"}, error]
    body = run(runtime).json()
    assert (body["exit_code"], body["stdout"], body["stderr"], body["timed_out"]) == (
        3,
        "out\n",
        "err\n",
        False,
    )


def test_a_timed_out_command_keeps_what_it_printed(
    runtime: TestClient, api: FakeOpenSandbox
) -> None:
    timeout = {"type": "error", "error": {"ename": "CommandTimeout", "evalue": "-1"}}
    api.command_events = [stdout("partial\n"), timeout]
    body = run(runtime, timeout_seconds=1).json()
    assert (body["timed_out"], body["exit_code"], body["stdout"]) == (True, None, "partial\n")


def test_long_output_is_cut(runtime: TestClient, api: FakeOpenSandbox) -> None:
    api.command_events = [stdout("a" * 50_000), stdout("b" * 50_000), DONE]
    assert len(run(runtime).json()["stdout"]) == sandboxes.MAX_OUTPUT


def test_a_command_that_never_ran_is_502(runtime: TestClient, api: FakeOpenSandbox) -> None:
    api.command_events = [{"type": "error", "error": {"ename": "CommandExecError", "evalue": "x"}}]
    response = run(runtime)
    assert (response.status_code, response.json()["detail"]) == (
        502,
        "The sandbox could not run the command.",
    )


def test_a_refusing_sandbox_service_is_502(runtime: TestClient, api: FakeOpenSandbox) -> None:
    api.status = 401
    assert run(runtime).status_code == 502


def test_an_unreachable_sandbox_service_is_503() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    assert run(runtime_for(httpx.MockTransport(refuse))).status_code == 503


def test_a_silent_sandbox_service_is_504(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sandboxes, "GRACE_SECONDS", 0)

    async def hang(_request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200)

    assert run(runtime_for(httpx.MockTransport(hang)), timeout_seconds=1).status_code == 504


@pytest.mark.parametrize(
    "settings",
    [
        pytest.param(SETTINGS, id="no-sandboxes-yet"),
        pytest.param(SandboxServiceSettings.model_validate({}), id="outside-a-project"),
    ],
)
def test_a_project_without_sandboxes_runs_nothing(settings: SandboxServiceSettings) -> None:
    response = run(runtime_for(httpx.MockTransport(FakeOpenSandbox().handle), settings))
    assert (response.status_code, response.json()["detail"]) == (
        409,
        "The project has no sandboxes yet.",
    )


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"command": ""}, id="empty"),
        pytest.param({"command": "ls", "timeout_seconds": 241}, id="timeout-too-long"),
        pytest.param({"command": "ls", "extra": 1}, id="unknown-field"),
    ],
)
def test_invalid_runs_are_422(body: dict[str, Any]) -> None:
    assert TestClient(create_app()).post(RUN, json=body).status_code == 422
