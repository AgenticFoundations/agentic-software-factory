import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from asf_control_plane import dependencies
from asf_control_plane.dependencies import runtime_access
from asf_control_plane.projects.entities import ProjectRecord
from asf_control_plane.runtime_access import SharedRuntime
from asf_control_plane.settings import ClusterSettings
from asf_project_runtime.main import create_app as create_runtime_app
from conftest import Start, control_plane_app
from fastapi import FastAPI
from pydantic import ValidationError
from sqlalchemy import Engine
from sqlalchemy.orm import Session
from starlette.types import Message

Handler = Callable[[httpx.Request], httpx.Response]
REQUEST_ID = "ab" * 16


class FakeRuntimes:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http
        self.slugs: list[str] = []

    def url(self, slug: str, /) -> str:
        self.slugs.append(slug)
        return f"http://runtime-{slug}"


def add_project(engine: Engine, state: str = "active") -> UUID:
    with Session(engine) as session:
        project = ProjectRecord(
            slug=f"p-{uuid4().hex[:8]}",
            name="P",
            description="",
            state=state,
            max_sandboxes=1,
            harness_version="0.1.0",
        )
        session.add(project)
        session.commit()
        return project.id


def app_with_runtimes(engine: Engine, runtimes: FakeRuntimes) -> FastAPI:
    return control_plane_app(
        {
            dependencies.engine: lambda: engine,
            dependencies.runtime_access: lambda: runtimes,
            dependencies.runtime_http: lambda: runtimes.http,
        }
    )


@asynccontextmanager
async def started(app: FastAPI) -> AsyncIterator[dict[str, Any]]:
    """Runs the app's startup and shutdown around raw ASGI calls; the state goes in each scope."""
    async with app.router.lifespan_context(app) as state:
        yield dict(state or {})


def streamed(
    status: int, body: bytes = b"", headers: dict[str, str] | None = None
) -> httpx.Response:
    """A response read off the network, like a real runtime's, rather than one already in memory."""

    async def chunks() -> AsyncIterator[bytes]:
        yield body

    return httpx.Response(status, headers=headers, content=chunks())


def mock_runtimes(handler: Handler) -> FakeRuntimes:
    return FakeRuntimes(httpx.AsyncClient(transport=httpx.MockTransport(handler)))


def runtime_url(project_id: UUID, path: str) -> str:
    return f"/api/v1/projects/{project_id}/runtime/{path}"


def test_reaches_the_runtimes_public_routes(engine: Engine, start: Start) -> None:
    runtime = create_runtime_app()
    runtimes = FakeRuntimes(httpx.AsyncClient(transport=httpx.ASGITransport(runtime)))
    project_id = add_project(engine)
    response = start(app_with_runtimes(engine, runtimes)).get(runtime_url(project_id, "healthz"))
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["content-security-policy"] == "sandbox"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_forwards_to_the_projects_service_under_public(engine: Engine, start: Start) -> None:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return streamed(201, b'{"ok":true}')

    project_id = add_project(engine)
    response = start(app_with_runtimes(engine, mock_runtimes(record))).post(
        runtime_url(project_id, "agents/a%20b/chat?x=1&y=2"), json={"message": "hi"}
    )
    assert response.status_code == 201
    [request] = seen
    with Session(engine) as session:
        slug = session.get_one(ProjectRecord, project_id).slug
    assert str(request.url) == f"http://runtime-{slug}/public/agents/a%20b/chat?x=1&y=2"
    assert request.content == b'{"message":"hi"}'


def test_strips_control_plane_and_hop_by_hop_headers_both_ways(
    engine: Engine, start: Start
) -> None:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return streamed(
            200,
            headers={
                "content-type": "text/event-stream",
                "cache-control": "no-cache",
                "set-cookie": "session=stolen",
                "server": "runtime",
                "x-internal": "1",
                "content-security-policy": "default-src *",
            },
        )

    response = start(app_with_runtimes(engine, mock_runtimes(record))).get(
        runtime_url(add_project(engine), "events"),
        headers={
            "accept": "text/event-stream",
            "last-event-id": "7",
            "authorization": "Bearer user-token",
            "cookie": "CF_Authorization=jwt",
            "cf-access-jwt-assertion": "jwt",
            "x-forwarded-for": "10.0.0.1",
            "connection": "keep-alive, x-custom",
            "x-custom": "1",
            "user-agent": "caller-agent",
            "x-request-id": REQUEST_ID,
        },
    )
    [request] = seen
    # The forwarding client's own headers (host, user-agent, connection) are its, not the caller's.
    own = {"host", "user-agent", "connection", "content-length"}
    assert {k for k in request.headers if k not in own} == {
        "accept",
        "last-event-id",
        "accept-encoding",
        "x-request-id",
    }
    assert request.headers["user-agent"] != "caller-agent"
    assert request.headers["connection"] == "keep-alive"
    assert request.headers["accept-encoding"] == "identity"
    assert request.headers["x-request-id"] == REQUEST_ID
    assert "set-cookie" not in response.headers
    assert "x-internal" not in response.headers
    assert "server" not in response.headers
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["content-security-policy"] == "sandbox"


def test_passes_runtime_errors_through(engine: Engine, start: Start) -> None:
    def fail(_request: httpx.Request) -> httpx.Response:
        return streamed(418, b"teapot", {"content-type": "text/plain"})

    response = start(app_with_runtimes(engine, mock_runtimes(fail))).get(
        runtime_url(add_project(engine), "x")
    )
    assert (response.status_code, response.text) == (418, "teapot")


def test_a_stopped_projects_runtime_stays_reachable(engine: Engine, start: Start) -> None:
    def ok(_request: httpx.Request) -> httpx.Response:
        return streamed(200)

    project_id = add_project(engine, state="stopped")
    assert (
        start(app_with_runtimes(engine, mock_runtimes(ok)))
        .get(runtime_url(project_id, "x"))
        .status_code
        == 200
    )


def never_called(_request: httpx.Request) -> httpx.Response:
    raise AssertionError


@pytest.mark.parametrize(
    ("state", "path", "expected"),
    [
        pytest.param("deleting", "healthz", 409, id="deleting"),
        pytest.param("deleted", "healthz", 409, id="deleted"),
        pytest.param(None, "healthz", 404, id="unknown"),
        pytest.param("active", "%2e%2e/docs", 400, id="dot-dot"),
        pytest.param("active", "a/%2E/b", 400, id="dot"),
    ],
)
def test_refuses_before_reaching_a_runtime(
    engine: Engine,
    state: str | None,
    path: str,
    expected: int,
    start: Start,
) -> None:
    project_id = add_project(engine, state) if state else uuid4()
    response = start(app_with_runtimes(engine, mock_runtimes(never_called))).get(
        runtime_url(project_id, path)
    )
    assert response.status_code == expected
    assert response.headers["content-type"] == "application/problem+json"


def test_an_unreachable_runtime_is_503(engine: Engine, start: Start) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    response = start(app_with_runtimes(engine, mock_runtimes(refuse))).get(
        runtime_url(add_project(engine), "x")
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "The project's runtime is unreachable. Try again later."


async def test_streams_each_chunk_as_it_arrives(engine: Engine) -> None:
    first_delivered = asyncio.Event()

    async def events() -> AsyncIterator[bytes]:
        yield b"data: one\n\n"
        # Sent only once the first event reached the caller: a buffering forward never gets here.
        await asyncio.wait_for(first_delivered.wait(), timeout=5)
        yield b"data: two\n\n"

    def stream(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=events())

    app = app_with_runtimes(engine, mock_runtimes(stream))
    chunks: list[bytes] = []
    request_sent = False

    async def receive() -> Message:
        nonlocal request_sent
        if request_sent:
            await asyncio.Event().wait()
        request_sent = True
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: Message) -> None:
        if message["type"] == "http.response.body" and message.get("body"):
            chunks.append(message["body"])
            first_delivered.set()

    path = runtime_url(add_project(engine), "events")
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [(b"host", b"localhost")],
        "client": ("127.0.0.1", 1),
        "server": ("localhost", 80),
    }
    async with started(app) as state:
        await app(scope | {"state": state}, receive, send)
    assert chunks == [b"data: one\n\n", b"data: two\n\n"]


def test_development_sends_every_project_to_the_one_local_runtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ASF_KUBE_CONTEXT", "k3d-asf-dev")
    monkeypatch.setenv("ASF_RUNTIME_URL", "http://127.0.0.1:8001/")
    access = runtime_access(ClusterSettings.model_validate({}), SharedRuntime("http://cluster"))
    assert access == SharedRuntime("http://127.0.0.1:8001")
    assert access.url("demo") == access.url("other") == "http://127.0.0.1:8001"


def test_deployed_projects_are_reached_in_the_cluster(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ASF_RUNTIME_URL", raising=False)
    cluster = SharedRuntime("http://cluster")
    assert runtime_access(ClusterSettings.model_validate({}), cluster) is cluster


def test_one_shared_runtime_is_refused_inside_the_cluster(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ASF_KUBE_CONTEXT", raising=False)
    monkeypatch.setenv("ASF_RUNTIME_URL", "http://127.0.0.1:8001")
    with pytest.raises(ValidationError, match="development"):
        ClusterSettings.model_validate({})


def test_a_header_sent_twice_keeps_both_values(engine: Engine, start: Start) -> None:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return streamed(200)

    start(app_with_runtimes(engine, mock_runtimes(record))).get(
        runtime_url(add_project(engine), "x"),
        headers=[("accept", "text/event-stream"), ("accept", "application/json")],
    )
    [request] = seen
    assert request.headers.get_list("accept") == ["text/event-stream", "application/json"]


async def test_a_caller_leaving_mid_stream_closes_the_runtime_stream(engine: Engine) -> None:
    upstream_closed = asyncio.Event()

    async def endless() -> AsyncIterator[bytes]:
        try:
            yield b"data: one\n\n"
            await asyncio.Event().wait()
        finally:
            upstream_closed.set()

    def stream(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=endless())

    app = app_with_runtimes(engine, mock_runtimes(stream))
    first_chunk_sent = asyncio.Event()
    messages = iter([{"type": "http.request", "body": b"", "more_body": False}])

    async def receive() -> Message:
        if (message := next(messages, None)) is not None:
            return message
        await first_chunk_sent.wait()
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        if message["type"] == "http.response.body" and message.get("body"):
            first_chunk_sent.set()

    path = runtime_url(add_project(engine), "events")
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [(b"host", b"localhost")],
        "client": ("127.0.0.1", 1),
        "server": ("localhost", 80),
    }
    async with started(app) as state:
        await asyncio.wait_for(app(scope | {"state": state}, receive, send), timeout=5)
    await asyncio.wait_for(upstream_closed.wait(), timeout=5)
