from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from asf_control_plane.common import EXAMPLE_PROJECT_ID, EXAMPLE_TIME, Page, RequestModel, example

# Up to 40: `asf-<slug>` and names derived from it must fit Kubernetes' 63-character limit.
Slug = Annotated[
    str,
    Field(
        pattern=r"^[a-z0-9]([a-z0-9-]{0,38}[a-z0-9])?$",
        description="Unique, URL-safe name: lowercase letters, digits and dashes, 1-40 "
        "characters, starting and ending alphanumeric. Names the Kubernetes namespace "
        "`asf-<slug>`. Immutable.",
    ),
]
NAME = "Human-readable name, shown in the UI."
DESCRIPTION = "What the project is for."
MAX_SANDBOXES = "Maximum concurrent sandboxes; created on demand as agents are added."
Name = Annotated[str, Field(min_length=1, max_length=100, description=NAME)]
Description = Annotated[str, Field(max_length=2000, description=DESCRIPTION)]
# Up to 10: caps one project's share of the cluster.
MaxSandboxes = Annotated[int, Field(ge=1, le=10, description=MAX_SANDBOXES)]
ProjectStatus = Literal["active", "stopped", "deleted"]


class ProjectCreate(RequestModel):
    """A project to create."""

    model_config = example(
        {"slug": "demo", "name": "Demo", "max_sandboxes": 2, "agents": ["coder"]}
    )

    slug: Slug
    name: Name
    description: Description = ""
    max_sandboxes: MaxSandboxes = 1
    agents: list[str] = Field(
        default_factory=list,
        description="Agent definition keys to add on creation.",
    )


class ProjectUpdate(RequestModel):
    """Changes to a project. Omitted or `null` fields are left unchanged."""

    model_config = example({"max_sandboxes": 3})

    name: Name | None = Field(default=None, description=NAME)
    description: Description | None = Field(default=None, description=DESCRIPTION)
    max_sandboxes: MaxSandboxes | None = Field(default=None, description=MAX_SANDBOXES)


class Project(BaseModel):
    """A namespace with its own runtime, agents and sandboxes."""

    model_config = example(
        {
            "id": EXAMPLE_PROJECT_ID,
            "slug": "demo",
            "name": "Demo",
            "description": "",
            "status": "active",
            "max_sandboxes": 2,
            "harness_version": "0.1.0",
            "created_at": EXAMPLE_TIME,
            "updated_at": EXAMPLE_TIME,
        }
    )

    id: UUID = Field(description="Unique id, assigned by the server.")
    slug: Slug
    name: Name
    description: Description
    status: ProjectStatus = Field(
        description="`active`: agents can work. `stopped`: sandboxes removed, runtime up for "
        "chat history. `deleted`: resources removed, config kept for restore."
    )
    max_sandboxes: MaxSandboxes
    harness_version: str = Field(description="Agent harness version the runtime runs, as `X.Y.Z`.")
    created_at: datetime = Field(description="Creation time (UTC).")
    updated_at: datetime = Field(description="Last change (UTC).")


class ProjectList(Page):
    """A paginated collection of projects."""

    items: list[Project] = Field(description="Projects ordered by creation time, newest first.")
