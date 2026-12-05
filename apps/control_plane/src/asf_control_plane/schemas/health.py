from typing import Literal

from pydantic import BaseModel, Field

from asf_control_plane.schemas.common import example


class HealthResponse(BaseModel):
    """Result of a health check."""

    model_config = example({"status": "ok"})

    status: Literal["ok"] = Field(description="`ok` when the check passes.")
