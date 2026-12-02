from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    """Error body for failures the API handles itself (not request validation)."""

    detail: str = Field(
        description="What went wrong, without upstream internals.",
        examples=["Model unavailable (ModelConnectionError). Try again later."],
    )
