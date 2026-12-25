"""Every error reaches the caller as RFC 9457 problem details, never with internals."""

from collections.abc import Iterator
from uuid import uuid4

import pytest
from asf_control_plane import responses as control_plane_responses
from asf_control_plane.dependencies import get_session
from asf_control_plane.errors import ControlPlaneError
from asf_control_plane.main import create_app
from asf_http.problems import ServiceError, StatusCodes
from asf_project_runtime.api import responses as runtime_responses
from asf_project_runtime.errors import ProjectRuntimeError
from asf_project_runtime.main import create_app as create_runtime_app
from conftest import LOCAL, control_plane_app
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

PROBLEM = "application/problem+json"
INTERNALS = "secret internals"


@pytest.fixture
def problem_client() -> Iterator[TestClient]:
    with Session() as session:
        app = control_plane_app({get_session: lambda: session})

        @app.get("/boom")
        def boom() -> None:
            raise RuntimeError(INTERNALS)

        with TestClient(app, base_url=LOCAL, raise_server_exceptions=False) as client:
            yield client


def test_unbuilt_endpoint_is_a_501_problem(problem_client: TestClient) -> None:
    response = problem_client.get("/api/v1/admin/projects")
    assert response.status_code == 501
    assert response.headers["content-type"] == PROBLEM
    assert response.json()["detail"] == "Not implemented yet."


def test_invalid_input_is_a_422_problem_listing_each_field(problem_client: TestClient) -> None:
    response = problem_client.post(f"/api/v1/projects/{uuid4()}/agents", json={"agent_key": 1})
    assert response.status_code == 422
    assert response.headers["content-type"] == PROBLEM
    assert [error["loc"] for error in response.json()["errors"]] == [["body", "agent_key"]]


def test_unexpected_error_hides_internals(problem_client: TestClient) -> None:
    response = problem_client.get("/boom")
    assert response.status_code == 500
    assert INTERNALS not in response.text
    assert response.headers["content-type"] == PROBLEM
    assert response.json() == {
        "type": "about:blank",
        "title": "Internal Server Error",
        "status": 500,
        "detail": "Internal error.",
    }


def test_unknown_body_field_is_a_422_problem(problem_client: TestClient) -> None:
    response = problem_client.post(
        f"/api/v1/projects/{uuid4()}/agents", json={"agent_key": "coder", "nmae": "x"}
    )
    assert response.status_code == 422
    assert [(e["loc"], e["type"]) for e in response.json()["errors"]] == [
        (["body", "nmae"], "extra_forbidden")
    ]


def subclasses(base: type[ServiceError]) -> set[type[ServiceError]]:
    found = set(base.__subclasses__())
    return found.union(*(subclasses(error) for error in found))


def errors_of(module: str) -> set[type[ServiceError]]:
    return {error for error in subclasses(ServiceError) if error.__module__.startswith(module)}


@pytest.mark.parametrize(
    ("base", "status_codes", "served", "unserved"),
    [
        pytest.param(
            ControlPlaneError,
            control_plane_responses.STATUS_CODES,
            errors_of("asf_model_client") | errors_of("asf_pagination"),
            set[type[ServiceError]](),
            id="control-plane",
        ),
        # The runtime uses the model, its sandboxes and the project's code only inside a chat
        # stream: their errors reach the client as events, or the model as failed tool calls. A
        # run's errors stay in the work loop, which runs it again.
        pytest.param(
            ProjectRuntimeError,
            runtime_responses.STATUS_CODES,
            errors_of("asf_pagination"),
            errors_of("asf_project_runtime.sandboxes")
            | errors_of("asf_project_runtime.repository")
            | errors_of("asf_project_runtime.capabilities")
            | errors_of("asf_project_runtime.loop"),
            id="project-runtime",
        ),
    ],
)
def test_every_error_has_a_status(
    base: type[ServiceError],
    status_codes: StatusCodes,
    served: set[type[ServiceError]],
    unserved: set[type[ServiceError]],
) -> None:
    create_app()
    create_runtime_app()
    assert (subclasses(base) - unserved) | served == set(status_codes)
