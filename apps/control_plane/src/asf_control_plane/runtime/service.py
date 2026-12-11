from urllib.parse import quote
from uuid import UUID

import httpx
import structlog
from asgi_correlation_id import correlation_id
from fastapi import Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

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
    slug = project.slug
    # Ends the transaction now: a forwarded stream can last minutes.
    session.close()
    return slug


def public_path(path: str, query: str) -> str:
    if any(segment in {".", ".."} for segment in path.split("/")):
        raise RuntimePathError
    return f"/public/{quote(path, safe='/')}" + (f"?{query}" if query else "")


async def forward(
    request: Request, http: httpx.AsyncClient, runtime_url: str, path: str
) -> StreamingResponse:
    headers = {k: v for k, v in request.headers.items() if k in FORWARDED_REQUEST_HEADERS}
    headers["accept-encoding"] = "identity"
    if request_id := correlation_id.get():
        headers["x-request-id"] = request_id
    upstream_request = http.build_request(
        request.method,
        runtime_url + public_path(path, request.url.query),
        headers=headers,
        content=await request.body(),
    )
    try:
        upstream = await http.send(upstream_request, stream=True)
    except httpx.TransportError as exc:
        log.warning("runtime_unreachable", log_id="7e3b0a", error_type=type(exc).__name__)
        raise RuntimeUnavailableError from exc
    returned = {k: v for k, v in upstream.headers.items() if k in RETURNED_RESPONSE_HEADERS}
    # Raw bytes, as they arrived: each chunk is passed on at once, so event streams aren't held.
    return StreamingResponse(
        upstream.aiter_raw(),
        status_code=upstream.status_code,
        headers=returned | RESPONSE_GUARD_HEADERS,
        background=BackgroundTask(upstream.aclose),
    )
