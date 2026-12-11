"""Every error reaches the caller as RFC 9457 problem details, never with internals."""

from collections.abc import Iterator
from uuid import uuid4

import pytest
from asf_control_plane.dependencies import get_session
from asf_control_plane.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

PROBLEM = "application/problem+json"
INTERNALS = "secret internals"


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app()

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError(INTERNALS)

    with Session() as session:
        app.dependency_overrides[get_session] = lambda: session
        yield TestClient(app, base_url="http://localhost", raise_server_exceptions=False)


def test_unbuilt_endpoint_is_a_501_problem(client: TestClient) -> None:
    response = client.get("/api/v1/admin/projects")
    assert response.status_code == 501
    assert response.headers["content-type"] == PROBLEM
    assert response.json()["detail"] == "Not implemented yet."


def test_invalid_input_is_a_422_problem_listing_each_field(client: TestClient) -> None:
    response = client.post(f"/api/v1/projects/{uuid4()}/agents", json={"agent_key": 1})
    assert response.status_code == 422
    assert response.headers["content-type"] == PROBLEM
    assert [error["loc"] for error in response.json()["errors"]] == [["body", "agent_key"]]


def test_unexpected_error_hides_internals(client: TestClient) -> None:
    response = client.get("/boom")
    assert response.status_code == 500
    assert INTERNALS not in response.text
    assert response.headers["content-type"] == PROBLEM
    assert response.json() == {
        "type": "about:blank",
        "title": "Internal Server Error",
        "status": 500,
        "detail": "Internal error.",
    }


def test_unknown_body_field_is_a_422_problem(client: TestClient) -> None:
    response = client.post(
        f"/api/v1/projects/{uuid4()}/agents", json={"agent_key": "coder", "nmae": "x"}
    )
    assert response.status_code == 422
    assert [(e["loc"], e["type"]) for e in response.json()["errors"]] == [
        (["body", "nmae"], "extra_forbidden")
    ]
