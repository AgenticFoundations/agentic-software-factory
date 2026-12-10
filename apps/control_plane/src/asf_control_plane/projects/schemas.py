from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field

from asf_control_plane.common import EXAMPLE_PROJECT_ID, EXAMPLE_TIME, Page, RequestModel, example

# Resources are named `asf-<slug>`; these slugs would collide with ASF's own (`asf-system`).
RESERVED_SLUGS = {"system"}
RESERVED_SLUG_MESSAGE = "This slug is reserved."


def not_reserved(slug: str) -> str:
    if slug in RESERVED_SLUGS:
        raise ValueError(RESERVED_SLUG_MESSAGE)
    return slug


# Up to 40: resource names derived from the slug must fit a 63-character limit.
Slug = Annotated[
    str,
    Field(
        pattern=r"^[a-z0-9]([a-z0-9-]{0,38}[a-z0-9])?$",
        description="Unique, URL-safe name: lowercase letters, digits and dashes, 1-40 "
        "characters, starting and ending alphanumeric; `system` is reserved. Immutable, and "
        "never reused by another project, even after it is deleted.",
    ),
    AfterValidator(not_reserved),
]
NAME_DOC = "Human-readable name, shown in the UI."
DESCRIPTION_DOC = "What the project is for."
MAX_SANDBOXES_DOC = "Maximum concurrent sandboxes for the project's agents."
# Postgres text can't store NUL characters.
NO_NUL_PATTERN = r"^[^\x00]*$"
Name = Annotated[
    str, Field(min_length=1, max_length=100, pattern=NO_NUL_PATTERN, description=NAME_DOC)
]
Description = Annotated[
    str, Field(max_length=2000, pattern=NO_NUL_PATTERN, description=DESCRIPTION_DOC)
]
# Up to 10: caps one project's share of the platform's capacity.
MaxSandboxes = Annotated[int, Field(ge=1, le=10, description=MAX_SANDBOXES_DOC)]
ProjectStatus = Literal["active", "stopped", "deleted"]
SyncState = Literal["pending", "synced", "failed"]


class ProjectCreate(RequestModel):
    """A project to create."""

    model_config = example({"slug": "demo", "name": "Demo", "max_sandboxes": 2})

    slug: Slug
    name: Name
    description: Description = ""
    max_sandboxes: MaxSandboxes = 1


class ProjectUpdate(RequestModel):
    """Changes to a project. Omitted or `null` fields are left unchanged."""

    model_config = example({"max_sandboxes": 3})

    name: Name | None = Field(default=None, description=NAME_DOC)
    description: Description | None = Field(default=None, description=DESCRIPTION_DOC)
    max_sandboxes: MaxSandboxes | None = Field(default=None, description=MAX_SANDBOXES_DOC)


class Project(BaseModel):
    """A project: its settings and lifecycle status."""

    model_config = example(
        {
            "id": EXAMPLE_PROJECT_ID,
            "slug": "demo",
            "name": "Demo",
            "description": "",
            "status": "active",
            "sync_state": "synced",
            "sync_error": None,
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
        description="`active`: in development. `stopped`: paused until started again. "
        "`deleted`: everything it ran and stored is removed; settings are kept and the slug "
        "stays taken."
    )
    sync_state: SyncState = Field(
        description="Whether the project's resources match its `status`, updated in the "
        "background. `pending`: being brought in line. `synced`: they match. `failed`: the last "
        "attempt failed; it is retried automatically and `sync_error` says why."
    )
    sync_error: str | None = Field(
        description="Why the last attempt failed, when `sync_state` is `failed`; otherwise null."
    )
    max_sandboxes: MaxSandboxes
    harness_version: str = Field(
        description="Agent harness version for the project's runtime, as `X.Y.Z`; the "
        "server's configured version at creation."
    )
    created_at: datetime = Field(description="Creation time (UTC).")
    updated_at: datetime = Field(description="Last change (UTC).")


class ProjectList(Page):
    """A paginated collection of projects."""

    items: list[Project] = Field(description="Projects ordered by creation time, newest first.")
