import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from asf_control_plane.dependencies import get_role_model_factory, load_asf_env, role_model_factory
from asf_control_plane.main import create_app
from fastapi.testclient import TestClient
from kubernetes.config import kube_config
from pydantic_ai.exceptions import ModelHTTPError, ModelRateLimitError, ModelServerError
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
LOCAL = "http://localhost"
ERROR_CATEGORY = type[ModelRateLimitError | ModelServerError] | None


def client_with_fake_model(fn: ModelFn) -> TestClient:
    def fake_model_for(role: str) -> Model:
        return FunctionModel(fn, model_name=role)

    app = create_app()
    app.dependency_overrides[get_role_model_factory] = lambda: fake_model_for
    return TestClient(app, base_url=LOCAL)


KUBECONFIG = """
apiVersion: v1
kind: Config
clusters: [{name: test, cluster: {server: "https://127.0.0.1:1"}}]
users: [{name: test, user: {}}]
contexts: [{name: test, context: {cluster: test, user: test}}]
"""


@pytest.fixture
def empty_workdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty working directory, so no developer `.env` is read."""
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def config_env(empty_workdir: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    config = empty_workdir / "asf.yaml"
    config.write_text("role_models: {default: model-a, coder: model-b}\n")
    monkeypatch.setenv("ASF_CONFIG_PATH", str(config))
    return empty_workdir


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


def test_healthz() -> None:
    assert client_with_fake_model(pong).get("/healthz").json() == {"status": "ok"}


def test_unknown_host_is_rejected() -> None:
    assert (
        client_with_fake_model(pong).get("/healthz", headers={"host": "evil.example"}).status_code
        == 400
    )


def test_ping_forwards_role_max_tokens_and_usage() -> None:
    seen: dict[str, Any] = {}

    def fn(_messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen["max_tokens"] = (info.model_settings or {}).get("max_tokens")
        usage = RequestUsage(input_tokens=11, output_tokens=7)
        return ModelResponse(parts=[TextPart("pong")], usage=usage, finish_reason="stop")

    body = client_with_fake_model(fn).post(PING, json={"role": "coder", "max_tokens": 50}).json()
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
        pytest.param(ModelServerError, 503, 503, id="server-error-is-temporary"),
        pytest.param(ModelRateLimitError, 429, 503, id="rate-limit-is-temporary"),
        pytest.param(None, 401, 502, id="bad-key-is-refused"),
        pytest.param(None, 404, 502, id="unknown-model-is-refused"),
    ],
)
def test_gateway_errors_map_to_status_without_leaking_body(
    category: ERROR_CATEGORY, status: int, expected: int
) -> None:
    response = client_with_fake_model(raising_http_error(category, status)).post(PING, json={})
    assert response.status_code == expected
    assert UPSTREAM_BODY not in response.text
    assert isinstance(response.json()["detail"], str)


def test_thinking_only_answer_is_502_not_500() -> None:
    def fn(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=[ThinkingPart("hmm")], finish_reason="stop")

    response = client_with_fake_model(fn).post(PING, json={})
    assert response.status_code == 502
    assert "no usable answer" in response.json()["detail"]


def test_max_tokens_used_up_by_thinking_is_502_with_hint() -> None:
    def fn(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=[ThinkingPart("long thought")], finish_reason="length")

    response = client_with_fake_model(fn).post(PING, json={})
    assert response.status_code == 502
    assert "max_tokens" in response.json()["detail"]


@pytest.mark.usefixtures("config_env")
def test_real_wiring_builds_model_from_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASF_LLM_BASE_URL", "http://gateway.invalid/v1")
    monkeypatch.setenv("ASF_LLM_API_KEY", "test-key")
    model_for = role_model_factory(os.environ["ASF_CONFIG_PATH"])
    assert isinstance(model_for("coder"), OpenAIChatModel)
    assert model_for("coder").model_name == "model-b"
    assert model_for("unknown").model_name == "model-a"


def test_dotenv_supplies_only_asf_keys_and_the_shell_wins(
    config_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # setenv first so monkeypatch restores these keys, whatever the .env loader sets.
    for key in ("ASF_LLM_BASE_URL", "UNRELATED_SECRET"):
        monkeypatch.setenv(key, "")
        monkeypatch.delenv(key)
    shell_value = "from-shell"
    monkeypatch.setenv("ASF_LLM_API_KEY", shell_value)
    (config_env / ".env").write_text(
        "ASF_LLM_BASE_URL=http://from-dotenv.invalid/v1\n"
        "ASF_LLM_API_KEY=from-dotenv\n"
        "UNRELATED_SECRET=leak\n"
    )
    load_asf_env(".env")
    assert os.environ["ASF_LLM_BASE_URL"] == "http://from-dotenv.invalid/v1"
    assert os.environ["ASF_LLM_API_KEY"] == shell_value
    assert "UNRELATED_SECRET" not in os.environ


@pytest.mark.usefixtures("empty_workdir")
def test_bad_config_fails_at_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASF_CONFIG_PATH", "missing.yaml")
    with pytest.raises(FileNotFoundError), TestClient(create_app(), base_url=LOCAL):
        pass


# The database is migrated before startup_env changes directory: migrations use a relative path.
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
    assert disposed == [app.state.engine]
    assert not [log for log in logs if log["event"] == "reconciler_pass_failed"]


@pytest.mark.usefixtures("config_env")
def test_missing_runtime_gateway_settings_fail_startup_without_echoing_the_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    key = "key-that-must-not-leak"
    monkeypatch.setenv("ASF_LLM_BASE_URL", "http://gateway.invalid/v1")
    monkeypatch.setenv("ASF_LLM_API_KEY", key)
    for name in ("ASF_RUNTIME_LLM_BASE_URL", "ASF_RUNTIME_LLM_CIDR"):
        monkeypatch.delenv(name, raising=False)
    with (
        pytest.raises(ValueError, match="cidr") as raised,
        TestClient(create_app(), base_url=LOCAL),
    ):
        pass
    assert key not in str(raised.value)
