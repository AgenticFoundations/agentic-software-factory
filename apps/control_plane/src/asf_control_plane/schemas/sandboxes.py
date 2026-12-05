from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from asf_control_plane.schemas.common import Page

SandboxPhase = Literal["Pending", "Running", "Succeeded", "Failed", "Unknown"]

SANDBOX_EXAMPLE = {
    "project_id": "0b7d6c1e-4a52-4d8f-9a39-1f0c2e7b9d11",
    "name": "sandbox-7xk2p",
    "phase": "Running",
    "agent_ids": ["5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f"],
    "created_at": "2026-12-04T10:01:00Z",
}


class Sandbox(BaseModel):
    """A sandbox pod in a project's pool, live from Kubernetes."""

    project_id: UUID = Field(
        description="Owning project.", examples=[SANDBOX_EXAMPLE["project_id"]]
    )
    name: str = Field(description="Pod name.", examples=["sandbox-7xk2p"])
    phase: SandboxPhase = Field(description="Kubernetes pod phase.", examples=["Running"])
    agent_ids: list[UUID] = Field(
        description="Ids of the project agents working in it.",
        examples=[SANDBOX_EXAMPLE["agent_ids"]],
    )
    created_at: datetime = Field(description="When it started.", examples=["2026-12-04T10:01:00Z"])


class SandboxList(Page):
    """A page of sandboxes, by name."""

    items: list[Sandbox] = Field(description="The sandboxes.", examples=[[SANDBOX_EXAMPLE]])
