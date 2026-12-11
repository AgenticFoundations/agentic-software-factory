from asf_project_runtime.main import create_app
from fastapi.testclient import TestClient


def test_health_is_public() -> None:
    response = TestClient(create_app()).get("/public/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_documents_its_own_api() -> None:
    spec = create_app().openapi()
    assert spec["info"]["title"] == "ASF Project Runtime"
    assert set(spec["paths"]) == {"/public/healthz"}
