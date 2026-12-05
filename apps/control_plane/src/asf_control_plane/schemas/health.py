from typing import Literal

from pydantic import BaseModel, Field

from asf_control_plane.schemas.common import example


class HealthResponse(BaseModel):
    """A passing health check. If the process is down, there is no response at all."""

    model_config = example({"status": "ok"})

    status: Literal["ok"] = Field(description="Always `ok`.")
