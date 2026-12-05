"""Path and query parameters used by several routers."""

from typing import Annotated
from uuid import UUID

from fastapi import Path, Query
from pydantic import BaseModel, Field

ProjectIdPath = Annotated[
    UUID, Path(description="Project id.", examples=["0b7d6c1e-4a52-4d8f-9a39-1f0c2e7b9d11"])
]


class PageQuery(BaseModel):
    """Which page of a list to return (cursor pagination)."""

    limit: int = Field(
        default=20, ge=1, le=100, description="Maximum items per page.", examples=[20]
    )
    cursor: str | None = Field(
        default=None,
        description="Opaque cursor from a previous page's `next_cursor`. Omit for the first page.",
        examples=["eyJpZCI6IjBiN2Q2YzFlIn0"],
    )


PageParams = Annotated[PageQuery, Query()]
