from pathlib import Path

import pytest
import yaml
from asf_project_runtime.api import dependencies
from asf_project_runtime.capabilities.catalog import project_capabilities
from asf_project_runtime.main import create_app
from conftest import FakeSandboxRunner, Start, project_runtime_app
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
)
from pydantic_ai.models import Model
from pydantic_ai.models.concurrency import ConcurrencyLimitedModel
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.openai import OpenAIChatModel

AGENT = {
    "id": "5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f",
    "agent_key": "chat",
    "name": "chat-1",
    "system_prompt": "Answer like a pirate.",
    "tools": [],
    "capabilities": ["chat"],
}
# As the control plane publishes it; the API leaves out the policy and skills.
SERVED = AGENT | {"permission_policy": "read_only", "skills": []}


def unused_model(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
    raise AssertionError


def app_with_model(model: Model) -> FastAPI:
    return project_runtime_app(
        {
            dependencies.model: lambda: model,
            dependencies.capability_registry: lambda: project_capabilities(
                FakeSandboxRunner(Path("unused"))
            ),
        }
    )


def test_health_is_public(start: Start) -> None:
    response = start(project_runtime_app()).get("/public/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_the_model_comes_from_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "asf.yaml"
    config.write_text("role_models: {default: model-a}\n")
    monkeypatch.setenv("ASF_CONFIG_PATH", str(config))
    monkeypatch.setenv("ASF_LLM_BASE_URL", "http://gateway.invalid/v1")
    monkeypatch.setenv("ASF_LLM_API_KEY", "test-key")
    model = dependencies.model()
    assert isinstance(model, ConcurrencyLimitedModel)
    assert isinstance(model.wrapped, OpenAIChatModel)
    assert model.wrapped.model_name == "model-a"


def test_missing_gateway_settings_fail_startup_without_echoing_the_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "asf.yaml"
    config.write_text("role_models: {default: model-a}\n")
    monkeypatch.setenv("ASF_CONFIG_PATH", str(config))
    monkeypatch.delenv("ASF_LLM_BASE_URL", raising=False)
    key = "key-that-must-not-leak"
    monkeypatch.setenv("ASF_LLM_API_KEY", key)
    with pytest.raises(ValueError, match="base_url") as raised, TestClient(create_app()):
        pass
    assert key not in str(raised.value)


def test_a_missing_data_path_fails_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ASF_DATA_PATH")
    with pytest.raises(ValueError, match="data_path"), TestClient(project_runtime_app()):
        pass


def test_agents_are_read_from_the_file_on_every_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, start: Start
) -> None:
    agents = tmp_path / "agents.yaml"
    monkeypatch.setenv("ASF_AGENTS_PATH", str(agents))
    client = start(project_runtime_app())
    agents.write_text("[]")
    assert client.get("/public/agents").json() == {"items": []}
    agents.write_text(yaml.safe_dump([SERVED]))
    assert client.get("/public/agents").json() == {"items": [AGENT]}


def test_an_agent_with_an_unknown_policy_is_not_served(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, start: Start
) -> None:
    agents = tmp_path / "agents.yaml"
    monkeypatch.setenv("ASF_AGENTS_PATH", str(agents))
    client = start(app_with_model(FunctionModel(unused_model)))
    refused = AGENT | {
        "id": "6a2e9d4c-1b7f-4a3e-9c5d-8e0f2b6a4d1c",
        "name": "reviewer-1",
        "permission_policy": "reviewer",
        "skills": [],
    }
    agents.write_text(yaml.safe_dump([SERVED, refused]))
    assert client.get("/public/agents").json() == {"items": [AGENT]}
    chat = {
        "threadId": "t1",
        "runId": "r1",
        "messages": [{"id": "u1", "role": "user", "content": "hi"}],
    }
    response = client.post(f"/public/agents/{refused['id']}/chat", json=chat)
    assert response.status_code == 404


def test_without_an_agents_file_there_are_no_agents(
    monkeypatch: pytest.MonkeyPatch, start: Start
) -> None:
    monkeypatch.delenv("ASF_AGENTS_PATH", raising=False)
    assert start(project_runtime_app()).get("/public/agents").json() == {"items": []}


def test_an_unusable_agents_file_keeps_the_agents_already_served(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, start: Start
) -> None:
    agents = tmp_path / "agents.yaml"
    monkeypatch.setenv("ASF_AGENTS_PATH", str(agents))
    client = start(project_runtime_app())
    agents.write_text(yaml.safe_dump([SERVED]))
    assert client.get("/public/agents").json() == {"items": [AGENT]}
    for unusable in ("- not: an agent\n", "[unclosed\n", "5\n", "[unclosed\n"):
        agents.write_text(unusable)
        assert client.get("/public/agents").json() == {"items": [AGENT]}
    agents.write_text("[]")
    assert client.get("/public/agents").json() == {"items": []}


def test_an_unreadable_agents_file_is_an_internal_error_without_details(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    agents = tmp_path / "agents.yaml"
    agents.write_text("- not: an agent\n")
    monkeypatch.setenv("ASF_AGENTS_PATH", str(agents))
    app = project_runtime_app()
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/public/agents")
    assert response.status_code == 500
    assert response.json()["detail"] == "Internal error."
    assert str(agents) not in response.text
