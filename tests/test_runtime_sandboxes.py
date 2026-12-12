import socket
import threading
import time
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
import uvicorn
from asf_project_runtime import sandboxes
from asf_project_runtime.main import create_app
from asf_project_runtime.sandboxes import Sandboxes, SandboxSettings, get_sandboxes, sandbox_url
from fastapi.testclient import TestClient
from pydantic import ValidationError
from swerex import server

RUN = "/public/run"
TOKEN = uuid4().hex
ROOT = Path(__file__).parents[1]


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="module")
def helper_url() -> Iterator[str]:
    """A real sandbox helper, served in this process instead of in a sandbox."""
    port = free_port()
    server.AUTH_TOKEN = TOKEN
    helper = uvicorn.Server(uvicorn.Config(server.app, host="127.0.0.1", port=port))
    thread = threading.Thread(target=helper.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 30
    while not helper.started:
        assert time.monotonic() < deadline, "the helper never started"
        time.sleep(0.1)
    yield f"http://127.0.0.1:{port}"
    helper.should_exit = True
    thread.join()
    server.AUTH_TOKEN = ""


def runtime_for(**settings: str) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_sandboxes] = lambda: Sandboxes(
        SandboxSettings.model_validate(settings)
    )
    return TestClient(app)


@pytest.fixture
def runtime(helper_url: str) -> TestClient:
    return runtime_for(token=TOKEN, url=helper_url)


def test_a_command_runs_and_its_output_comes_back(runtime: TestClient) -> None:
    response = runtime.post(RUN, json={"command": "echo hello"})
    assert response.json() == {
        "sandbox": "sandbox-0",
        "timed_out": False,
        "exit_code": 0,
        "stdout": "hello\n",
        "stderr": "",
    }


def test_a_failing_command_reports_its_exit_code_and_both_streams(runtime: TestClient) -> None:
    response = runtime.post(
        RUN, json={"command": "echo out; echo err >&2; exit 3", "sandbox": "sandbox-2"}
    )
    assert response.status_code == 200
    assert response.json() | {"sandbox": None} == {
        "sandbox": None,
        "timed_out": False,
        "exit_code": 3,
        "stdout": "out\n",
        "stderr": "err\n",
    }


def test_a_command_is_stopped_at_its_timeout(runtime: TestClient) -> None:
    started = time.monotonic()
    response = runtime.post(RUN, json={"command": "sleep 30", "timeout_seconds": 1})
    assert response.json()["timed_out"] is True
    assert response.json()["exit_code"] is None
    assert time.monotonic() - started < 10


def test_long_output_is_cut(runtime: TestClient) -> None:
    response = runtime.post(RUN, json={"command": "head -c 70000 /dev/zero | tr '\\0' a"})
    assert len(response.json()["stdout"]) == sandboxes.MAX_OUTPUT


def test_a_sandbox_that_refuses_the_token_is_502(helper_url: str) -> None:
    response = runtime_for(token=uuid4().hex, url=helper_url).post(RUN, json={"command": "echo hi"})
    assert (response.status_code, response.json()["detail"]) == (
        502,
        "The sandbox refused the command.",
    )


def test_an_unreachable_sandbox_is_503() -> None:
    runtime = runtime_for(token=TOKEN, url=f"http://127.0.0.1:{free_port()}")
    assert runtime.post(RUN, json={"command": "echo hi"}).status_code == 503


def test_a_sandbox_that_stops_answering_is_504(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sandboxes, "GRACE_SECONDS", 0)
    with socket.socket() as silent:
        silent.bind(("127.0.0.1", 0))
        silent.listen()
        port = silent.getsockname()[1]
        runtime = runtime_for(token=TOKEN, url=f"http://127.0.0.1:{port}")
        response = runtime.post(RUN, json={"command": "echo hi", "timeout_seconds": 1})
    assert response.status_code == 504


def test_a_project_without_sandboxes_runs_nothing() -> None:
    response = runtime_for().post(RUN, json={"command": "echo hi"})
    assert (response.status_code, response.json()["detail"]) == (
        409,
        "The project has no sandboxes yet.",
    )


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"command": ""}, id="empty"),
        pytest.param({"command": "ls", "sandbox": "other-pod"}, id="not-a-sandbox-name"),
        pytest.param({"command": "ls", "timeout_seconds": 301}, id="timeout-too-long"),
        pytest.param({"command": "ls", "extra": 1}, id="unknown-field"),
    ],
)
def test_invalid_runs_are_422(body: dict[str, Any]) -> None:
    assert runtime_for().post(RUN, json=body).status_code == 422


def test_sandboxes_are_reached_by_name_in_the_cluster() -> None:
    settings = SandboxSettings.model_validate({"token": TOKEN})
    assert sandbox_url(settings, "sandbox-1") == "http://sandbox-1.sandbox:8000"


def test_the_shared_development_sandbox_is_refused_in_a_cluster(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.43.0.1")
    with pytest.raises(ValidationError, match="development"):
        SandboxSettings.model_validate({"url": "http://127.0.0.1:8002"})


def test_the_runtime_and_its_sandboxes_use_the_same_swe_rex() -> None:
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    packages = {p["name"]: p for p in lock["package"]}
    # One locked version, depended on by both: a harness release builds both images from it.
    assert [p["name"] for p in lock["package"]].count("swe-rex") == 1
    for app in ("asf-project-runtime", "asf-sandbox-runtime"):
        assert "swe-rex" in [d["name"] for d in packages[app]["dependencies"]]
