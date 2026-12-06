from typing import Annotated
from uuid import UUID

from fastapi import Path, Query
from pydantic import BaseModel, Field

from asf_control_plane.common import EXAMPLE_PROJECT_ID

ProjectIdPath = Annotated[
    UUID,
    Path(description="Project id, assigned when it was created.", examples=[EXAMPLE_PROJECT_ID]),
]


class PageQuery(BaseModel):
    limit: int = Field(default=20, ge=1, le=100, description="Maximum items per page.")
    cursor: str | None = Field(
        default=None,
        max_length=512,
        description="`next_cursor` from the previous page; omit for the first page.",
    )


PageParams = Annotated[PageQuery, Query()]
