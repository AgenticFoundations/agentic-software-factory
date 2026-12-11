from pathlib import Path

import pytest
from asf_project_runtime.main import create_app, get_model
from fastapi.testclient import TestClient
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.openai import OpenAIChatModel

UPSTREAM_BODY = "upstream-body-with-the-prompt"


def client_with_model(model: Model) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_model] = lambda: model
    return TestClient(app)


def test_health_is_public() -> None:
    response = TestClient(create_app()).get("/public/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_documents_its_own_api() -> None:
    spec = create_app().openapi()
    assert spec["info"]["title"] == "ASF Project Runtime"
    assert set(spec["paths"]) == {"/public/healthz", "/public/ask-model"}


def test_ask_model_returns_the_answer() -> None:
    def pong(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=[TextPart("pong")])

    model = FunctionModel(pong, model_name="local-coder")
    response = client_with_model(model).post("/public/ask-model", json={"prompt": "ping"})
    assert response.json() == {"output": "pong", "model_alias": "local-coder"}


def test_a_refused_model_call_is_502_without_the_gateway_body() -> None:
    def refuse(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        raise ModelHTTPError(status_code=401, model_name="m", body=UPSTREAM_BODY)

    response = client_with_model(FunctionModel(refuse)).post(
        "/public/ask-model", json={"prompt": "ping"}
    )
    assert response.status_code == 502
    assert UPSTREAM_BODY not in response.text


def test_the_model_comes_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    config = tmp_path / "asf.yaml"
    config.write_text("role_models: {default: model-a}\n")
    monkeypatch.setenv("ASF_CONFIG_PATH", str(config))
    monkeypatch.setenv("ASF_LLM_BASE_URL", "http://gateway.invalid/v1")
    monkeypatch.setenv("ASF_LLM_API_KEY", "test-key")
    get_model.cache_clear()
    try:
        model = get_model()
    finally:
        get_model.cache_clear()
    assert isinstance(model, OpenAIChatModel)
    assert model.model_name == "model-a"
