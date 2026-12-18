from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
import yaml
from asf_project_runtime.agents.service import get_model
from asf_project_runtime.api.dependencies import get_request_model
from asf_project_runtime.main import create_app
from fastapi.testclient import TestClient
from pydantic_ai.exceptions import ModelHTTPError, ModelServerError
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    SystemPromptPart,
    TextPart,
    ThinkingPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.openai import OpenAIChatModel

ASK = "/public/ask-model"
UPSTREAM_BODY = "upstream-body-with-the-prompt"
AGENT = {
    "id": "5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f",
    "agent_key": "chat",
    "name": "chat-1",
    "system_prompt": "Answer like a pirate.",
    "tools": [],
    "capabilities": ["chat"],
}


def answering(response: ModelResponse) -> FunctionModel:
    return FunctionModel(lambda _messages, _info: response, model_name="local-coder")


def raising(status: int, *, temporary: bool) -> FunctionModel:
    def fn(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        category = ModelServerError if temporary else None
        raise ModelHTTPError.for_category(
            category, status_code=status, model_name="m", body=UPSTREAM_BODY
        )

    return FunctionModel(fn)


@pytest.fixture
def bare_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.chdir(tmp_path)
    yield tmp_path


def client_with_model(model: Model) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_request_model] = lambda: model
    return TestClient(app)


def test_health_is_public() -> None:
    response = TestClient(create_app()).get("/public/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_documents_its_own_api() -> None:
    spec = create_app().openapi()
    assert spec["info"]["title"] == "ASF Project Runtime"
    assert set(spec["paths"]) == {"/public/healthz", ASK, "/public/agents", "/public/run"}
    assert spec["paths"][ASK]["post"]["operationId"] == "ask_model"


def test_ask_returns_the_answer_and_forwards_max_tokens() -> None:
    seen: dict[str, object] = {}

    def fn(_messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen["max_tokens"] = (info.model_settings or {}).get("max_tokens")
        return ModelResponse(parts=[TextPart("pong")])

    model = FunctionModel(fn, model_name="local-coder")
    response = client_with_model(model).post(ASK, json={"prompt": "ping", "max_tokens": 50})
    assert response.json() == {"output": "pong", "model_alias": "local-coder"}
    assert seen["max_tokens"] == 50


@pytest.mark.parametrize(
    ("model", "expected", "detail"),
    [
        pytest.param(
            raising(503, temporary=True),
            503,
            "The model is unreachable, overloaded or rate-limited. Try again later.",
            id="temporary-is-503",
        ),
        pytest.param(
            raising(401, temporary=False),
            502,
            "The gateway rejected the request: bad key, unknown model alias or prompt too long.",
            id="refused-is-502",
        ),
        pytest.param(
            answering(ModelResponse(parts=[ThinkingPart("hmm")], finish_reason="length")),
            502,
            "The model used all max_tokens before answering.",
            id="max-tokens-used-up",
        ),
        pytest.param(
            answering(ModelResponse(parts=[ThinkingPart("hmm")], finish_reason="stop")),
            502,
            "The model returned no usable answer.",
            id="no-usable-answer",
        ),
    ],
)
def test_failures_are_problem_details_without_the_gateway_body(
    model: Model, expected: int, detail: str
) -> None:
    response = client_with_model(model).post(ASK, json={"prompt": "ping"})
    assert response.status_code == expected
    assert response.json()["detail"] == detail
    assert response.headers["content-type"] == "application/problem+json"
    assert UPSTREAM_BODY not in response.text


def test_invalid_input_is_a_problem() -> None:
    response = client_with_model(answering(ModelResponse(parts=[]))).post(
        ASK, json={"prompt": "ping", "max_tokens": 0}
    )
    assert response.status_code == 422
    assert response.headers["content-type"] == "application/problem+json"


def test_the_model_comes_from_the_environment(
    bare_config: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = bare_config / "asf.yaml"
    config.write_text("role_models: {default: model-a}\n")
    monkeypatch.setenv("ASF_CONFIG_PATH", str(config))
    monkeypatch.setenv("ASF_LLM_BASE_URL", "http://gateway.invalid/v1")
    monkeypatch.setenv("ASF_LLM_API_KEY", "test-key")
    with TestClient(create_app()):
        model = get_model()
    assert isinstance(model, OpenAIChatModel)
    assert model.model_name == "model-a"


def test_missing_gateway_settings_fail_startup_without_echoing_the_key(
    bare_config: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = bare_config / "asf.yaml"
    config.write_text("role_models: {default: model-a}\n")
    monkeypatch.setenv("ASF_CONFIG_PATH", str(config))
    monkeypatch.delenv("ASF_LLM_BASE_URL", raising=False)
    key = "key-that-must-not-leak"
    monkeypatch.setenv("ASF_LLM_API_KEY", key)
    with pytest.raises(ValueError, match="base_url") as raised, TestClient(create_app()):
        pass
    assert key not in str(raised.value)


def test_agents_are_read_from_the_file_on_every_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    agents = tmp_path / "agents.yaml"
    monkeypatch.setenv("ASF_AGENTS_PATH", str(agents))
    client = TestClient(create_app())
    agents.write_text("[]")
    assert client.get("/public/agents").json() == {"items": []}
    agents.write_text(yaml.safe_dump([AGENT | {"permission_policy": "read_only"}]))
    assert client.get("/public/agents").json() == {"items": [AGENT]}


def test_an_agent_with_an_unknown_policy_is_not_served(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    agents = tmp_path / "agents.yaml"
    monkeypatch.setenv("ASF_AGENTS_PATH", str(agents))
    client = client_with_model(raising(500, temporary=False))
    refused = AGENT | {
        "id": "6a2e9d4c-1b7f-4a3e-9c5d-8e0f2b6a4d1c",
        "name": "reviewer-1",
        "permission_policy": "reviewer",
    }
    agents.write_text(yaml.safe_dump([AGENT | {"permission_policy": "read_only"}, refused]))
    assert client.get("/public/agents").json() == {"items": [AGENT]}
    response = client.post(ASK, json={"prompt": "hi", "agent_id": refused["id"]})
    assert response.status_code == 404


def test_without_an_agents_file_there_are_no_agents(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ASF_AGENTS_PATH", raising=False)
    assert TestClient(create_app()).get("/public/agents").json() == {"items": []}


def system_prompts_seen(seen: list[str]) -> FunctionModel:
    def fn(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        seen.extend(
            part.content
            for message in messages
            for part in message.parts
            if isinstance(part, SystemPromptPart)
        )
        return ModelResponse(parts=[TextPart("arr")])

    return FunctionModel(fn, model_name="local-coder")


def test_ask_uses_the_agents_system_prompt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    agents = tmp_path / "agents.yaml"
    agents.write_text(yaml.safe_dump([AGENT | {"permission_policy": "read_only"}]))
    monkeypatch.setenv("ASF_AGENTS_PATH", str(agents))
    seen: list[str] = []
    client = client_with_model(system_prompts_seen(seen))
    assert client.post(ASK, json={"prompt": "hi", "agent_id": AGENT["id"]}).status_code == 200
    assert seen == ["Answer like a pirate."]
    seen.clear()
    assert client.post(ASK, json={"prompt": "hi"}).status_code == 200
    assert seen == []
    unknown = client.post(ASK, json={"prompt": "hi", "agent_id": str(uuid4())})
    assert unknown.status_code == 404
    assert unknown.json()["detail"] == "The project has no agent with this id."
    assert unknown.headers["content-type"] == "application/problem+json"


def test_an_unreadable_agents_file_is_an_internal_error_without_details(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    agents = tmp_path / "agents.yaml"
    agents.write_text("- not: an agent\n")
    monkeypatch.setenv("ASF_AGENTS_PATH", str(agents))
    response = TestClient(create_app(), raise_server_exceptions=False).get("/public/agents")
    assert response.status_code == 500
    assert response.json()["detail"] == "Internal error."
    assert str(agents) not in response.text
