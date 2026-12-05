from pydantic import BaseModel, Field


class Page(BaseModel):
    """One page of a list. Subclasses add `items`."""

    next_cursor: str | None = Field(
        description="Pass as `cursor` to get the next page. Null on the last page.",
        examples=["eyJpZCI6IjBiN2Q2YzFlIn0"],
    )
