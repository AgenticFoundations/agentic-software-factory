import pytest
from conftest import control_plane_app
from fastapi.testclient import TestClient


@pytest.mark.parametrize(
    ("gateway_validates_host", "host", "status"),
    [
        pytest.param(None, "localhost", 200, id="default-serves-local"),
        pytest.param(None, "asf.localhost", 400, id="default-refuses-others"),
        pytest.param("true", "asf.localhost", 200, id="gateway-owns-host-names"),
        pytest.param("true", "localhost", 200, id="probes-keep-working"),
    ],
)
def test_the_host_check_depends_on_who_validates_hosts(
    monkeypatch: pytest.MonkeyPatch, gateway_validates_host: str | None, host: str, status: int
) -> None:
    if gateway_validates_host is None:
        monkeypatch.delenv("ASF_GATEWAY_VALIDATES_HOST", raising=False)
    else:
        monkeypatch.setenv("ASF_GATEWAY_VALIDATES_HOST", gateway_validates_host)
    with TestClient(control_plane_app(), base_url=f"http://{host}") as client:
        assert client.get("/healthz").status_code == status
