from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    detail: str = Field(
        description="What went wrong.", examples=["Model unavailable: connection refused"]
    )


class HealthResponse(BaseModel):
    status: str = Field(description="Always `ok` when the service is running.", examples=["ok"])
