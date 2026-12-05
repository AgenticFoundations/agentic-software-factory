"""Query parameters shared by every list endpoint (cursor pagination)."""

from typing import Annotated

from fastapi import Query

DEFAULT_LIMIT = 20
MAX_LIMIT = 100

Limit = Annotated[
    int,
    Query(ge=1, le=MAX_LIMIT, description="Maximum items per page.", examples=[DEFAULT_LIMIT]),
]
Cursor = Annotated[
    str | None,
    Query(
        description="Opaque cursor from a previous page's `next_cursor`. Omit for the first page.",
        examples=["eyJpZCI6IjBiN2Q2YzFlIn0"],
    ),
]
