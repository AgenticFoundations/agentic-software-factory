from collections.abc import Iterator
from pathlib import Path

import pytest
from asf_control_plane import web
from conftest import LOCAL, control_plane_app
from fastapi.testclient import TestClient

INDEX = "<!doctype html><title>ASF</title>"
PROBLEM = "application/problem+json"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text(INDEX)
    (tmp_path / "assets" / "app.js").write_text("console.log('asf')")
    monkeypatch.setattr(web, "WEB_DIST", tmp_path)
    with TestClient(control_plane_app(), base_url=LOCAL, follow_redirects=False) as client:
        yield client


@pytest.mark.parametrize(
    "path",
    [
        pytest.param("/", id="root"),
        pytest.param("/projects/demo", id="client-side-route"),
        pytest.param("/apiary", id="api-lookalike"),
    ],
)
def test_pages_serve_the_web_ui(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 200
    assert response.text == INDEX


def test_assets_are_served(client: TestClient) -> None:
    response = client.get("/assets/app.js")
    assert response.status_code == 200
    assert "javascript" in response.headers["content-type"]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        pytest.param("GET", "/api", id="api-root"),
        pytest.param("GET", "/api/v1/nope", id="unknown-api-path"),
        pytest.param("GET", "/assets/missing.js", id="missing-asset"),
        pytest.param("POST", "/projects/demo", id="page-with-wrong-method"),
    ],
)
def test_misses_are_404_problems(client: TestClient, method: str, path: str) -> None:
    response = client.request(method, path)
    assert response.status_code == 404
    assert response.headers["content-type"] == PROBLEM


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [
        pytest.param("GET", "/healthz", 200, id="health"),
        pytest.param("GET", "/openapi.json", 200, id="openapi"),
        pytest.param("GET", "/api/v1/ping-model", 405, id="wrong-method"),
        pytest.param("GET", "/healthz/", 307, id="trailing-slash"),
    ],
)
def test_the_api_answers_before_the_web_ui(
    client: TestClient, method: str, path: str, status: int
) -> None:
    response = client.request(method, path)
    assert response.status_code == status
    assert "text/html" not in response.headers.get("content-type", "")


def test_without_a_build_the_api_still_serves(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(web, "WEB_DIST", tmp_path)
    with TestClient(control_plane_app(), base_url=LOCAL) as client:
        assert client.get("/").status_code == 404
        assert client.get("/healthz").status_code == 200
