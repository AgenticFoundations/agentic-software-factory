from typing import Annotated
from uuid import UUID

from fastapi import Path, Query
from pydantic import BaseModel, Field
from pydantic.json_schema import SkipJsonSchema

from asf_control_plane.common import EXAMPLE_CURSOR, EXAMPLE_PROJECT_ID

ProjectIdPath = Annotated[
    UUID,
    Path(description="Project id, assigned when it was created.", examples=[EXAMPLE_PROJECT_ID]),
]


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
