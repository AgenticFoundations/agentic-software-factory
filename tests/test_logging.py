import ast
import asyncio
import json
import logging
import re
from collections import Counter
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from asf_control_plane.main import create_app
from conftest import LOCAL, control_plane_app, project_runtime_app
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from pydantic import ValidationError

SOURCE_ROOTS = (Path("apps"), Path("packages"))
LOG_METHODS = {
    *("debug", "info", "warning", "error", "exception", "critical", "msg", "warn", "fatal", "log"),
    *("adebug", "ainfo", "awarning", "aerror", "aexception", "acritical", "amsg", "alog"),
}
LOG_ID = re.compile(r"[0-9a-f]{6}")
STREAM_SECONDS = 0.2


Trees = list[tuple[Path, ast.AST]]


@pytest.fixture(scope="module")
def trees() -> Trees:
    return [
        (path, ast.parse(path.read_text(encoding="utf-8")))
        for root in SOURCE_ROOTS
        for path in sorted(root.rglob("*.py"))
    ]


def is_log_call(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in LOG_METHODS
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "log"
    )


def log_ids(trees: Trees) -> list[tuple[str, str | None]]:
    calls = []
    for path, tree in trees:
        for node in ast.walk(tree):
            if is_log_call(node):
                assert isinstance(node, ast.Call)
                value = next((kw.value for kw in node.keywords if kw.arg == "log_id"), None)
                log_id = value.value if isinstance(value, ast.Constant) else None
                calls.append((f"{path}:{node.lineno}", log_id if isinstance(log_id, str) else None))
    return calls


def app_lines(captured: str) -> list[dict[str, Any]]:
    parsed = [json.loads(line) for line in captured.splitlines() if line.startswith("{")]
    return [line for line in parsed if line["logger"].startswith("asf_")]


def app_with_test_routes() -> FastAPI:
    app = control_plane_app()

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError

    @app.get("/stream")
    def stream() -> StreamingResponse:
        async def body() -> AsyncIterator[bytes]:
            yield b"start"
            await asyncio.sleep(STREAM_SECONDS)
            yield b"end"

        return StreamingResponse(body())

    return app


def test_every_log_call_has_a_unique_log_id(trees: Trees) -> None:
    calls = log_ids(trees)
    assert calls
    assert [where for where, log_id in calls if not LOG_ID.fullmatch(log_id or "")] == []
    counts = Counter(log_id for _, log_id in calls if log_id)
    assert [log_id for log_id, count in counts.items() if count > 1] == []


def test_loggers_are_named_log(trees: Trees) -> None:
    misnamed = [
        f"{path}:{node.lineno}"
        for path, tree in trees
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Call)
        and ast.unparse(node.value.func).endswith("get_logger")
        and [ast.unparse(target) for target in node.targets] != ["log"]
    ]
    assert misnamed == []


def test_every_line_of_a_request_carries_its_request_id(capsys: pytest.CaptureFixture[str]) -> None:
    with TestClient(control_plane_app(), base_url=LOCAL) as client:
        response = client.get("/api/v1/admin/projects")
    logged = app_lines(capsys.readouterr().err)
    assert [line["event"] for line in logged] == ["endpoint_not_implemented", "request_completed"]
    assert {line["request_id"] for line in logged} == {response.headers["x-request-id"]}
    access = logged[-1]
    assert access["status"] == 501
    assert access["method"] == "GET"
    assert access["path"] == "/api/v1/admin/projects"
    assert access["service"] == "control-plane"
    assert isinstance(access["duration_ms"], float)
    assert LOG_ID.fullmatch(access["log_id"])


def test_path_params_are_on_every_line_of_the_request(capsys: pytest.CaptureFixture[str]) -> None:
    project_id = str(uuid4())
    with TestClient(control_plane_app(), base_url=LOCAL) as client:
        client.post(f"/api/v1/projects/{project_id}/restore")
    logged = app_lines(capsys.readouterr().err)
    assert [line["event"] for line in logged] == ["endpoint_not_implemented", "request_completed"]
    assert {line["project_id"] for line in logged} == {project_id}


@pytest.mark.parametrize(
    ("app", "path", "service"),
    [
        pytest.param(control_plane_app, "/healthz", "control-plane", id="control-plane"),
        pytest.param(project_runtime_app, "/public/healthz", "project-runtime", id="runtime"),
    ],
)
def test_an_incoming_request_id_is_reused(
    app: Callable[[], FastAPI], path: str, service: str, capsys: pytest.CaptureFixture[str]
) -> None:
    sent = uuid4().hex
    with TestClient(app(), base_url=LOCAL) as client:
        response = client.get(path, headers={"X-Request-ID": sent})
    access = app_lines(capsys.readouterr().err)[-1]
    assert response.headers["x-request-id"] == sent
    assert (access["event"], access["request_id"], access["service"]) == (
        "request_completed",
        sent,
        service,
    )


def test_a_malformed_request_id_is_replaced() -> None:
    with TestClient(control_plane_app(), base_url=LOCAL) as client:
        response = client.get("/healthz", headers={"X-Request-ID": "forged id"})
    assert response.headers["x-request-id"] != "forged id"


def test_a_crash_is_logged_as_500_and_returns_the_request_id(
    capsys: pytest.CaptureFixture[str],
) -> None:
    app = app_with_test_routes()
    with TestClient(app, base_url=LOCAL, raise_server_exceptions=False) as client:
        response = client.get("/boom")
    access = app_lines(capsys.readouterr().err)[-1]
    assert response.status_code == 500
    assert access["status"] == 500
    assert access["request_id"] == response.headers["x-request-id"]


def test_a_stream_is_logged_after_its_body_is_sent(capsys: pytest.CaptureFixture[str]) -> None:
    with TestClient(app_with_test_routes(), base_url=LOCAL) as client:
        response = client.get("/stream")
    access = app_lines(capsys.readouterr().err)[-1]
    assert response.content == b"startend"
    assert access["status"] == 200
    assert access["duration_ms"] >= STREAM_SECONDS * 1000


def test_an_unknown_log_format_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASF_LOG_FORMAT", "jsno")
    with pytest.raises(ValidationError):
        create_app()


@pytest.fixture
def restore_levels() -> Iterator[None]:
    loggers = [logging.getLogger(name) for name in (None, "httpx", "opensandbox")]
    levels = [logger.level for logger in loggers]
    yield
    for logger, level in zip(loggers, levels, strict=True):
        logger.setLevel(level)


@pytest.mark.usefixtures("restore_levels")
def test_configured_levels_add_to_the_apps_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASF_LOG_LEVEL", "WARNING")
    monkeypatch.setenv("ASF_LOG_LEVELS", '{"httpx": "ERROR"}')
    create_app()
    assert [logging.getLevelName(logging.getLogger(name).level) for name in (None, "httpx")] == [
        "WARNING",
        "ERROR",
    ]
    assert logging.getLogger("opensandbox").level == logging.ERROR
