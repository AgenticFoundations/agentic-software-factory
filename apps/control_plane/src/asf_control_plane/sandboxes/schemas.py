from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from asf_control_plane.common import (
    EXAMPLE_PROJECT_ID,
    EXAMPLE_SANDBOX_NAME,
    EXAMPLE_TIME,
    Page,
    example,
)
from asf_control_plane.sandbox_status import SandboxPhase


class Sandbox(BaseModel):
    """An isolated environment where agents run commands."""

    model_config = example(
        {
            "project_id": EXAMPLE_PROJECT_ID,
            "name": EXAMPLE_SANDBOX_NAME,
            "phase": "ready",
            "created_at": EXAMPLE_TIME,
        }
    )

    project_id: UUID = Field(description="Id of the project the sandbox belongs to.")
    name: str = Field(description="The sandbox's id, unique across all projects.")
    phase: SandboxPhase = Field(
        description="`starting`: not ready yet. `ready`: accepts commands. `stopped`: no longer "
        "running. `failed`: stopped by an error. `unknown`: its state can't be read."
    )
    created_at: datetime = Field(description="When the sandbox was created (UTC).")


class SandboxList(Page):
    """A paginated collection of sandboxes."""

    items: list[Sandbox] = Field(description="Sandboxes ordered by name.")
