from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from asf_control_plane.schemas.common import (
    EXAMPLE_AGENT_ID,
    EXAMPLE_PROJECT_ID,
    EXAMPLE_SANDBOX_NAME,
    EXAMPLE_TIME,
    Page,
    example,
)

SandboxPhase = Literal["Pending", "Running", "Succeeded", "Failed", "Unknown"]


class Sandbox(BaseModel):
    """An isolated environment where agents run commands, as reported by Kubernetes."""

    model_config = example(
        {
            "project_id": EXAMPLE_PROJECT_ID,
            "name": EXAMPLE_SANDBOX_NAME,
            "phase": "Running",
            "agent_ids": [EXAMPLE_AGENT_ID],
            "created_at": EXAMPLE_TIME,
        }
    )

    project_id: UUID = Field(description="Id of the project the sandbox belongs to.")
    name: str = Field(description="Name of the sandbox's Kubernetes pod.")
    phase: SandboxPhase = Field(description="Kubernetes pod phase.")
    agent_ids: list[UUID] = Field(description="Agents using this sandbox.")
    created_at: datetime = Field(description="When the sandbox was created (UTC).")


class SandboxList(Page):
    """A paginated collection of sandboxes."""

    items: list[Sandbox] = Field(description="Sandboxes ordered by name.")
