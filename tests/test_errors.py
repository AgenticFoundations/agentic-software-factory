"""Every error reaches the caller as RFC 9457 problem details, never with internals."""

import pytest
from asf_control_plane.dependencies import get_role_model_factory
from asf_control_plane.main import create_app
from fastapi.testclient import TestClient
from pydantic_ai.models.test import TestModel

PROBLEM = "application/problem+json"


@pytest.fixture
def client() -> TestClient:
    app = create_app()
    app.dependency_overrides[get_role_model_factory] = lambda: lambda _role: TestModel()

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret internals")

    return TestClient(app, raise_server_exceptions=False)


def test_unbuilt_endpoint_is_a_501_problem(client: TestClient) -> None:
    response = client.get("/api/v1/projects")
    assert response.status_code == 501
    assert response.headers["content-type"] == PROBLEM
    assert response.json()["detail"] == "Not implemented yet."


def test_invalid_input_is_a_422_problem_listing_each_field(client: TestClient) -> None:
    response = client.post("/api/v1/projects", json={"slug": "Not_Valid", "name": "x"})
    assert response.status_code == 422
    assert response.headers["content-type"] == PROBLEM
    assert [error["loc"] for error in response.json()["errors"]] == [["body", "slug"]]


def test_unexpected_error_hides_internals(client: TestClient) -> None:
    response = client.get("/boom")
    assert response.status_code == 500
    assert response.headers["content-type"] == PROBLEM
    assert response.json() == {
        "type": "about:blank",
        "title": "Internal Server Error",
        "status": 500,
        "detail": "Internal error.",
    }
