import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from asf_control_plane import dependencies
from asf_control_plane.dependencies import role_model_factory
from asf_control_plane.main import create_app
from asf_http.problems import ServiceError
from asf_model_client import (
    GatewayRejectedError,
    ModelTemporarilyUnavailableError,
    PromptTooLongError,
    load_config,
)
from conftest import LOCAL, Start, control_plane_app
from fastapi import FastAPI
from fastapi.testclient import TestClient
from kubernetes.config import kube_config
from pydantic_ai.exceptions import (
    ModelContextWindowExceededError,
    ModelEmptyResponseError,
    ModelHTTPError,
    ModelRateLimitError,
    ModelServerError,
)
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ThinkingPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.usage import RequestUsage
from sqlalchemy import Engine
from structlog.testing import capture_logs

ModelFn = Callable[[list[ModelMessage], AgentInfo], ModelResponse]
PING = "/api/v1/ping-model"
UPSTREAM_BODY = "secret-upstream-body"
ERROR_CATEGORY = (
    type[ModelRateLimitError | ModelServerError | ModelContextWindowExceededError] | None
)


def fake_model_app(fn: ModelFn) -> FastAPI:
    def fake_model_for(role: str) -> Model:
        return FunctionModel(fn, model_name=role)

    return control_plane_app({dependencies.role_models: lambda: fake_model_for})


KUBECONFIG = """
apiVersion: v1
kind: Config
clusters: [{name: test, cluster: {server: "https://127.0.0.1:1"}}]
users: [{name: test, user: {}}]
contexts: [{name: test, context: {cluster: test, user: test}}]
"""


@pytest.fixture
def config_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    config = tmp_path / "asf.yaml"
    config.write_text("role_models: {default: model-a, coder: model-b}\n")
    monkeypatch.setenv("ASF_CONFIG_PATH", str(config))
    return tmp_path


@pytest.fixture
def startup_env(config_env: Path, database_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Everything the control plane needs to start, with a cluster that is never called."""
    kubeconfig = config_env / "kubeconfig"
    kubeconfig.write_text(KUBECONFIG)
    monkeypatch.setenv("ASF_LLM_BASE_URL", "http://gateway.invalid/v1")
    monkeypatch.setenv("ASF_LLM_API_KEY", "test-key")
    monkeypatch.setenv("ASF_RUNTIME_LLM_BASE_URL", "http://gateway.invalid:4080/v1")
    monkeypatch.setenv("ASF_RUNTIME_LLM_CIDR", "192.0.2.10/32")
    monkeypatch.setenv("ASF_SANDBOX_API_URL", "http://sandbox-api.invalid")
    monkeypatch.setenv("ASF_SANDBOX_API_KEY", "test-key")
    monkeypatch.setenv("ASF_RUNTIME_SANDBOX_API_URL", "http://sandbox-api.invalid")
    monkeypatch.setenv("ASF_DATABASE_URL", database_url)
    monkeypatch.setenv("ASF_KUBE_CONTEXT", "test")
    # The Kubernetes client reads KUBECONFIG once, when imported.
    monkeypatch.setattr(kube_config, "KUBE_CONFIG_DEFAULT_LOCATION", str(kubeconfig))


def pong(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
    return ModelResponse(parts=[TextPart("pong")], finish_reason="stop")


def raising_http_error(category: ERROR_CATEGORY, status: int) -> ModelFn:
    def fn(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        raise ModelHTTPError.for_category(
            category, status_code=status, model_name="m", body=UPSTREAM_BODY
        )

    return fn


def test_ping_forwards_role_max_tokens_and_usage(
    start: Start,
) -> None:
    seen: dict[str, Any] = {}

    def fn(_messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen["max_tokens"] = (info.model_settings or {}).get("max_tokens")
        usage = RequestUsage(input_tokens=11, output_tokens=7)
        return ModelResponse(parts=[TextPart("pong")], usage=usage, finish_reason="stop")

    body = start(fake_model_app(fn)).post(PING, json={"role": "coder", "max_tokens": 50}).json()
    assert seen["max_tokens"] == 50
    assert body == {
        "output": "pong",
        "model_alias": "coder",
        "finish_reason": "stop",
        "input_tokens": 11,
        "output_tokens": 7,
    }


@pytest.mark.parametrize(
    ("category", "status", "expected"),
    [
        pytest.param(
            ModelServerError, 503, (503, ModelTemporarilyUnavailableError), id="server-error"
        ),
        pytest.param(
            ModelRateLimitError, 429, (503, ModelTemporarilyUnavailableError), id="rate-limit"
        ),
        pytest.param(None, 401, (502, GatewayRejectedError), id="bad-key"),
        pytest.param(None, 404, (502, GatewayRejectedError), id="unknown-model"),
        pytest.param(
            ModelContextWindowExceededError, 400, (502, PromptTooLongError), id="prompt-too-long"
        ),
    ],
)
def test_gateway_errors_map_to_status_without_leaking_body(
    category: ERROR_CATEGORY,
    status: int,
    expected: tuple[int, type[ServiceError]],
    start: Start,
) -> None:
    response = start(fake_model_app(raising_http_error(category, status))).post(PING, json={})
    assert (response.status_code, response.json()["detail"]) == (expected[0], expected[1].detail)
    assert UPSTREAM_BODY not in response.text


def test_an_empty_model_response_is_temporary(start: Start) -> None:
    def fn(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        raise ModelEmptyResponseError("m", "empty", body=UPSTREAM_BODY)

    response = start(fake_model_app(fn)).post(PING, json={})
    assert response.status_code == 503
    assert UPSTREAM_BODY not in response.text


def test_thinking_only_answer_is_502_not_500(
    start: Start,
) -> None:
    def fn(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=[ThinkingPart("hmm")], finish_reason="stop")

    response = start(fake_model_app(fn)).post(PING, json={})
    assert response.status_code == 502
    assert "no usable answer" in response.json()["detail"]


def test_max_tokens_used_up_by_thinking_is_502_with_hint(
    start: Start,
) -> None:
    def fn(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=[ThinkingPart("long thought")], finish_reason="length")

    response = start(fake_model_app(fn)).post(PING, json={})
    assert response.status_code == 502
    assert "max_tokens" in response.json()["detail"]


@pytest.mark.usefixtures("config_env")
def test_real_wiring_builds_model_from_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASF_LLM_BASE_URL", "http://gateway.invalid/v1")
    monkeypatch.setenv("ASF_LLM_API_KEY", "test-key")
    model_for = role_model_factory(load_config())
    assert isinstance(model_for("coder"), OpenAIChatModel)
    assert model_for("coder").model_name == "model-b"
    assert model_for("unknown").model_name == "model-a"


@pytest.mark.usefixtures("engine", "startup_env")
def test_bad_config_fails_at_startup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASF_CONFIG_PATH", str(tmp_path / "missing.yaml"))
    with pytest.raises(FileNotFoundError), TestClient(create_app(), base_url=LOCAL):
        pass


@pytest.mark.usefixtures("engine", "startup_env")
def test_startup_runs_the_reconciler_and_shutdown_disposes_the_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    disposed: list[Engine] = []
    dispose = Engine.dispose

    def spy(engine: Engine, close: bool = True) -> None:
        disposed.append(engine)
        dispose(engine, close)

    monkeypatch.setattr(Engine, "dispose", spy)
    app = create_app()
    with capture_logs() as logs, TestClient(app, base_url=LOCAL):
        deadline = time.monotonic() + 5
        while not any(log["event"] == "reconciler_leading" for log in logs):
            assert time.monotonic() < deadline, "the reconciler never ran"
            time.sleep(0.05)
        assert not disposed
    assert len(disposed) == 1
    assert not [log for log in logs if log["event"] == "reconciler_pass_failed"]


@pytest.mark.usefixtures("engine", "startup_env")
def test_missing_runtime_gateway_settings_fail_startup_without_echoing_the_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    key = "key-that-must-not-leak"
    monkeypatch.setenv("ASF_LLM_API_KEY", key)
    for name in ("ASF_RUNTIME_LLM_BASE_URL", "ASF_RUNTIME_LLM_CIDR"):
        monkeypatch.delenv(name, raising=False)
    with (
        pytest.raises(ValueError, match="cidr") as raised,
        TestClient(create_app(), base_url=LOCAL),
    ):
        pass
    assert key not in str(raised.value)
