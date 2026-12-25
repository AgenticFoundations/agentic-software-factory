from typing import Annotated

from fastapi import Query
from pydantic import BaseModel, Field
from pydantic.json_schema import SkipJsonSchema

EXAMPLE_CURSOR = "PnM6ZGVtbw=="


class PageQuery(BaseModel):
    limit: int = Field(
        default=20, ge=1, le=100, description="Maximum items per page.", examples=[20]
    )
    # Omitted rather than null when absent, so generated clients never send `cursor=null`.
    cursor: str | SkipJsonSchema[None] = Field(
        default=None,
        max_length=512,
        description="`next_cursor` from the previous page; omit for the first page.",
        examples=[EXAMPLE_CURSOR],
    )


PageParams = Annotated[PageQuery, Query()]


class Page(BaseModel):
    next_cursor: str | None = Field(
        description="Opaque cursor for retrieving the next page. "
        "Null if no further results are available.",
        examples=[EXAMPLE_CURSOR],
    )
