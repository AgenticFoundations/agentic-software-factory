"""Shared pieces for endpoints that are specified but not built yet (they return 501)."""

from typing import Annotated, Any, NoReturn
from uuid import UUID

from fastapi import HTTPException, Path, status

from asf_control_plane.routers.responses import error_response

NOT_IMPLEMENTED = "Not implemented yet."

ProjectIdPath = Annotated[
    UUID, Path(description="Project id.", examples=["0b7d6c1e-4a52-4d8f-9a39-1f0c2e7b9d11"])
]


def errors(described: dict[int, str] | None = None) -> dict[int | str, dict[str, Any]]:
    """OpenAPI `responses` for each error code and its description, plus 501 for a stub."""
    return {
        code: error_response(code, description)
        for code, description in {**(described or {}), 501: NOT_IMPLEMENTED}.items()
    }


def not_implemented() -> NoReturn:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, NOT_IMPLEMENTED)
