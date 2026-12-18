from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """A passing health or readiness check."""

    status: Literal["ok"] = Field(description="Always `ok`.", examples=["ok"])
