from collections.abc import AsyncIterator
from urllib.parse import quote
from uuid import UUID

import anyio
import httpx
import structlog
from asgi_correlation_id import correlation_id
from fastapi import Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from asf_control_plane.projects.service import GONE, get_project
from asf_control_plane.runtime.errors import (
    RuntimeDeletedError,
    RuntimePathError,
    RuntimeUnavailableError,
)

log = structlog.stdlib.get_logger(__name__)

# Allowlists, so nothing meant for the control plane reaches a runtime (its credentials,
# gateway and identity headers) and a runtime can't set cookies or other headers on its origin.
FORWARDED_REQUEST_HEADERS = {
    "accept",
    "accept-language",
    "cache-control",
    "content-length",
    "content-type",
    "if-match",
    "if-modified-since",
    "if-none-match",
    "last-event-id",
}
RETURNED_RESPONSE_HEADERS = {
    "cache-control",
    "content-disposition",
    "content-encoding",
    "content-language",
    "content-length",
    "content-type",
    "etag",
    "expires",
    "last-modified",
    "retry-after",
    "vary",
}
# Runtime responses are served from the control plane's origin; none may run script there.
RESPONSE_GUARD_HEADERS = {
    "content-security-policy": "sandbox",
    "x-content-type-options": "nosniff",
}


def runtime_slug(session: Session, project_id: UUID) -> str:
    project = get_project(session, project_id)
    if project.state in GONE:
        raise RuntimeDeletedError
    return project.slug


def public_path(path: str, query: str) -> str:
    if any(segment in {".", ".."} for segment in path.split("/")):
        raise RuntimePathError
    return f"/public/{quote(path, safe='/')}" + (f"?{query}" if query else "")


def has_body(request: Request) -> bool:
    return "content-length" in request.headers or "transfer-encoding" in request.headers


async def forward(
    request: Request, http: httpx.AsyncClient, runtime_url: str, path: str
) -> StreamingResponse:
    # A list, not a dict, so a header sent more than once keeps every value.
    headers = [(k, v) for k, v in request.headers.items() if k in FORWARDED_REQUEST_HEADERS]
    headers.append(("accept-encoding", "identity"))
    if request_id := correlation_id.get():
        headers.append(("x-request-id", request_id))
    upstream_request = http.build_request(
        request.method,
        runtime_url + public_path(path, request.url.query),
        headers=headers,
        # Streamed rather than read into memory, and only when there is one: an empty request
        # stays empty instead of becoming a chunked one.
        content=request.stream() if has_body(request) else None,
    )
    try:
        upstream = await http.send(upstream_request, stream=True)
    except httpx.TransportError as exc:
        log.warning("runtime_unreachable", log_id="7e3b0a", error_type=type(exc).__name__)
        raise RuntimeUnavailableError from exc
    returned = {k: v for k, v in upstream.headers.items() if k in RETURNED_RESPONSE_HEADERS}
    return StreamingResponse(
        relay(upstream),
        status_code=upstream.status_code,
        headers=returned | RESPONSE_GUARD_HEADERS,
    )


async def relay(upstream: httpx.Response) -> AsyncIterator[bytes]:
    # Raw bytes, as they arrived: each chunk is passed on at once, so event streams aren't held.
    try:
        async for chunk in upstream.aiter_raw():
            yield chunk
    finally:
        # Also when the caller disconnects mid-stream, which cancels this generator; shielded, so
        # the cancellation can't interrupt releasing the runtime's connection.
        with anyio.CancelScope(shield=True):
            await upstream.aclose()
