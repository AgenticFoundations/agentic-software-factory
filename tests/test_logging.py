import ast
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from asf_control_plane.main import create_app
from fastapi.testclient import TestClient

LOCAL = "http://localhost"
SOURCE_ROOTS = (Path("apps"), Path("packages"), Path("services"))
LOG_METHODS = {"debug", "info", "warning", "error", "exception", "critical"}
LOG_ID = re.compile(r"[0-9a-f]{6}")


def log_calls() -> list[tuple[str, str | None]]:
    calls = []
    for root in SOURCE_ROOTS:
        for path in sorted(root.rglob("*.py")):
            for node in ast.walk(ast.parse(path.read_text())):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr in LOG_METHODS
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "log"
                ):
                    log_id = next((kw.value for kw in node.keywords if kw.arg == "log_id"), None)
                    value = log_id.value if isinstance(log_id, ast.Constant) else None
                    calls.append((f"{path}:{node.lineno}", value))
    return calls


def app_lines(captured: str) -> list[dict[str, Any]]:
    parsed = [json.loads(line) for line in captured.splitlines() if line.startswith("{")]
    return [line for line in parsed if line["logger"].startswith("asf_")]


def test_every_log_call_has_a_unique_log_id() -> None:
    calls = log_calls()
    assert calls
    invalid = [where for where, log_id in calls if not LOG_ID.fullmatch(log_id or "")]
    assert invalid == []
    repeated = [log_id for log_id, count in Counter(i for _, i in calls).items() if count > 1]
    assert repeated == []


def test_every_line_of_a_request_carries_its_request_id(capsys: pytest.CaptureFixture[str]) -> None:
    response = TestClient(create_app(), base_url=LOCAL).get("/api/v1/projects")
    request_id = response.headers["x-request-id"]
    logged = app_lines(capsys.readouterr().err)
    assert [line["event"] for line in logged] == ["not_implemented", "request_completed"]
    assert {line["request_id"] for line in logged} == {request_id}
    access = logged[-1]
    assert access["status"] == 501
    assert access["method"] == "GET"
    assert access["path"] == "/api/v1/projects"
    assert access["service"] == "control-plane"
    assert isinstance(access["duration_ms"], float)
    assert LOG_ID.fullmatch(access["log_id"])


def test_an_incoming_request_id_is_reused(capsys: pytest.CaptureFixture[str]) -> None:
    sent = uuid4().hex
    response = TestClient(create_app(), base_url=LOCAL).get(
        "/healthz", headers={"X-Request-ID": sent}
    )
    assert response.headers["x-request-id"] == sent
    assert app_lines(capsys.readouterr().err)[-1]["request_id"] == sent


def test_a_malformed_request_id_is_replaced() -> None:
    response = TestClient(create_app(), base_url=LOCAL).get(
        "/healthz", headers={"X-Request-ID": "forged id"}
    )
    assert response.headers["x-request-id"] != "forged id"


def test_path_params_are_on_every_line_of_the_request(capsys: pytest.CaptureFixture[str]) -> None:
    project_id = str(uuid4())
    TestClient(create_app(), base_url=LOCAL).get(f"/api/v1/projects/{project_id}")
    logged = app_lines(capsys.readouterr().err)
    assert [line["event"] for line in logged] == ["not_implemented", "request_completed"]
    assert {line["project_id"] for line in logged} == {project_id}


def test_context_does_not_leak_between_requests(capsys: pytest.CaptureFixture[str]) -> None:
    client = TestClient(create_app(), base_url=LOCAL)
    client.get(f"/api/v1/projects/{uuid4()}")
    client.get("/healthz")
    assert "project_id" not in app_lines(capsys.readouterr().err)[-1]
