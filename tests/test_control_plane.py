from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from asf_control_plane.dependencies import get_role_model_factory
from asf_control_plane.main import create_app
from fastapi.testclient import TestClient
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ThinkingPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.usage import RequestUsage

ModelFn = Callable[[list[ModelMessage], AgentInfo], ModelResponse]
PING = "/api/v1/ping-model"
UPSTREAM_BODY = "secret-upstream-body"


def client_with_fake_model(fn: ModelFn) -> TestClient:
    def fake_model_for(role: str) -> Model:
        return FunctionModel(fn, model_name=role)

    app = create_app()
    app.dependency_overrides[get_role_model_factory] = lambda: fake_model_for
    return TestClient(app)


@pytest.fixture
def fresh_factory() -> Iterator[None]:
    get_role_model_factory.cache_clear()
    yield
    get_role_model_factory.cache_clear()


def pong(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
    return ModelResponse(parts=[TextPart("pong")], finish_reason="stop")


def http_error(status: int) -> ModelFn:
    def fn(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        raise ModelHTTPError(status_code=status, model_name="m", body=UPSTREAM_BODY)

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


@pytest.mark.parametrize(("upstream", "expected"), [(503, 503), (429, 503), (401, 502), (404, 502)])
def test_gateway_errors_map_to_status_without_leaking_body(upstream: int, expected: int) -> None:
    response = client_with_fake_model(http_error(upstream)).post(PING, json={})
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


@pytest.mark.usefixtures("fresh_factory")
def test_real_wiring_builds_model_from_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "asf.yaml"
    path.write_text("role_models: {default: model-a, coder: model-b}\n")
    monkeypatch.setenv("ASF_CONFIG_PATH", str(path))
    monkeypatch.setenv("ASF_LLM_BASE_URL", "http://gateway.invalid/v1")
    monkeypatch.setenv("ASF_LLM_API_KEY", "test-key")
    model = get_role_model_factory()("coder")
    assert isinstance(model, OpenAIChatModel) and model.model_name == "model-b"
