from collections.abc import Callable

from asf_control_plane.dependencies import get_model_factory
from asf_control_plane.main import create_app
from fastapi.testclient import TestClient
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel


def pong(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    return ModelResponse(parts=[TextPart("pong")])


def down(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    raise ModelHTTPError(status_code=503, model_name="m", body="down")


def client_with(fn: Callable[[list[ModelMessage], AgentInfo], ModelResponse]) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_model_factory] = lambda: (
        lambda role: FunctionModel(fn, model_name=f"fake-{role}")
    )
    return TestClient(app)


def test_healthz() -> None:
    assert client_with(pong).get("/healthz").json() == {"status": "ok"}


def test_ping_model() -> None:
    body = client_with(pong).post("/api/v1/ping-model", json={"role": "coder"}).json()
    assert body["output"] == "pong" and body["model"] == "fake-coder"


def test_ping_model_unavailable_returns_503() -> None:
    assert client_with(down).post("/api/v1/ping-model", json={}).status_code == 503
