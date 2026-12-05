from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from asf_control_plane.schemas.common import Page

SLUG_PATTERN = r"^[a-z0-9]([a-z0-9-]{0,38}[a-z0-9])?$"  # also a valid namespace suffix
Slug = Annotated[str, StringConstraints(pattern=SLUG_PATTERN)]
ProjectStatus = Literal["active", "stopped", "deleted"]

PROJECT_EXAMPLE = {
    "id": "0b7d6c1e-4a52-4d8f-9a39-1f0c2e7b9d11",
    "slug": "demo",
    "name": "Demo",
    "description": "A demo.",
    "status": "active",
    "max_sandboxes": 2,
    "harness_version": "0.1.0",
    "created_at": "2026-12-04T10:00:00Z",
    "updated_at": "2026-12-04T10:00:00Z",
}


class ProjectCreate(BaseModel):
    """A new project: its own namespace, runtime and sandbox pool."""

    slug: Slug = Field(
        description="Lowercase letters, digits, dashes (max 40). Unique; used in resource names.",
        examples=["demo"],
    )
    name: str = Field(min_length=1, max_length=100, description="Display name.", examples=["Demo"])
    description: str = Field(
        default="", max_length=2000, description="What the project is.", examples=["A demo."]
    )
    max_sandboxes: int = Field(
        default=1,
        ge=1,
        le=10,
        description="Most sandboxes the project may run at once.",
        examples=[2],
    )
    agents: list[str] = Field(
        default_factory=list,
        description="Keys of agent definitions to add right away.",
        examples=[["coder"]],
    )


class ProjectUpdate(BaseModel):
    """Fields to change. Omitted or null fields stay as they are."""

    name: str | None = Field(
        default=None, min_length=1, max_length=100, description="Display name.", examples=["Demo"]
    )
    description: str | None = Field(
        default=None, max_length=2000, description="What the project is.", examples=["A demo."]
    )
    max_sandboxes: int | None = Field(
        default=None,
        ge=1,
        le=10,
        description="Most sandboxes the project may run at once.",
        examples=[3],
    )


class Project(BaseModel):
    """A project."""

    id: UUID = Field(description="Project id.", examples=[PROJECT_EXAMPLE["id"]])
    slug: str = Field(description="Unique slug.", examples=["demo"])
    name: str = Field(description="Display name.", examples=["Demo"])
    description: str = Field(description="What the project is.", examples=["A demo."])
    status: ProjectStatus = Field(
        description="`active`: agents can work. `stopped`: sandboxes removed, runtime up. "
        "`deleted`: resources removed, config kept.",
        examples=["active"],
    )
    max_sandboxes: int = Field(
        description="Most sandboxes the project may run at once.", examples=[2]
    )
    harness_version: str = Field(
        description="Harness version the runtime runs.", examples=["0.1.0"]
    )
    created_at: datetime = Field(
        description="When it was created.", examples=["2026-12-04T10:00:00Z"]
    )
    updated_at: datetime = Field(description="Last change.", examples=["2026-12-04T10:00:00Z"])


class ProjectList(Page):
    """A page of projects, newest first."""

    items: list[Project] = Field(description="The projects.", examples=[[PROJECT_EXAMPLE]])
