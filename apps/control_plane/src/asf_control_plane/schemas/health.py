from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Liveness of the control plane process."""

    status: Literal["ok"] = Field(
        description="Always `ok` when the service is running.", examples=["ok"]
    )
