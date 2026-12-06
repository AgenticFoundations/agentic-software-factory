from pathlib import Path

import pytest
from asf_control_plane import web
from asf_control_plane.main import create_app
from fastapi.testclient import TestClient

INDEX = "<!doctype html><title>ASF</title>"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text(INDEX)
    (tmp_path / "assets" / "app.js").write_text("console.log('asf')")
    monkeypatch.setattr(web, "WEB_DIR", tmp_path)
    return TestClient(create_app(), base_url="http://localhost")


@pytest.mark.parametrize(
    "path",
    [
        pytest.param("/", id="root"),
        pytest.param("/projects/demo", id="client-side-route"),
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


def test_api_routes_win_over_the_web_ui(client: TestClient) -> None:
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/openapi.json").json()["info"]["title"] == "ASF Control Plane"


def test_unknown_api_path_is_a_404_problem(client: TestClient) -> None:
    response = client.get("/api/v1/nope")
    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"


def test_without_a_build_the_api_still_serves() -> None:
    client = TestClient(create_app(), base_url="http://localhost")
    assert client.get("/").status_code == 404
    assert client.get("/healthz").status_code == 200
