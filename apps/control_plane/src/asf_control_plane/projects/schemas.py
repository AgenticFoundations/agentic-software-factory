from typing import Annotated

from asf_contracts.project import DEFAULT_DRAFT_TIMEOUT_MINUTES
from asf_http.api import RequestModel
from asf_pagination.params import Page
from pydantic import AfterValidator, BaseModel, Field

from asf_control_plane.common import (
    MAX_DRAFT_TIMEOUT_MINUTES,
    MAX_SANDBOXES,
    MIN_DRAFT_TIMEOUT_MINUTES,
    MIN_SANDBOXES,
    SLUG_FORMAT,
    SLUG_PATTERN,
    ProjectId,
    ProjectState,
    Timestamp,
)

# Resources are named `asf-<slug>`; these slugs would collide with ASF's own (`asf-system`).
RESERVED_SLUGS = {"system"}
RESERVED_SLUG_MESSAGE = "This slug is reserved."


def not_reserved(slug: str) -> str:
    if slug in RESERVED_SLUGS:
        raise ValueError(RESERVED_SLUG_MESSAGE)
    return slug


Slug = Annotated[
    str,
    Field(
        pattern=SLUG_PATTERN,
        description=f"Unique, URL-safe name. {SLUG_FORMAT} `system` is reserved. Immutable, "
        "and never reused by another project, even after it is deleted.",
        examples=["demo"],
    ),
    AfterValidator(not_reserved),
]
NAME_DOC = "Human-readable name, shown in the UI."
DESCRIPTION_DOC = "What the project is for."
MAX_SANDBOXES_DOC = "Maximum concurrent sandboxes for the project's agents."
DRAFT_TIMEOUT_DOC = (
    "Minutes the product manager waits for the user to confirm a requirements draft before "
    "accepting it as written. Each new draft waits anew; a change applies to drafts made after it."
)
# Postgres text can't store NUL characters.
NO_NUL_PATTERN = r"^[^\x00]*$"
Name = Annotated[
    str,
    Field(
        min_length=1,
        max_length=100,
        pattern=NO_NUL_PATTERN,
        description=NAME_DOC,
        examples=["Demo"],
    ),
]
Description = Annotated[
    str,
    Field(
        max_length=2000,
        pattern=NO_NUL_PATTERN,
        description=DESCRIPTION_DOC,
        examples=["A to-do app for small teams."],
    ),
]
MaxSandboxes = Annotated[
    int,
    Field(ge=MIN_SANDBOXES, le=MAX_SANDBOXES, description=MAX_SANDBOXES_DOC, examples=[2]),
]
DraftTimeout = Annotated[
    int,
    Field(
        ge=MIN_DRAFT_TIMEOUT_MINUTES,
        le=MAX_DRAFT_TIMEOUT_MINUTES,
        description=DRAFT_TIMEOUT_DOC,
        examples=[60],
    ),
]


class ProjectCreate(RequestModel):
    """A project to create."""

    slug: Slug
    name: Name
    description: Description = ""
    max_sandboxes: MaxSandboxes = 1
    requirements_draft_timeout_minutes: DraftTimeout = DEFAULT_DRAFT_TIMEOUT_MINUTES


class ProjectUpdate(RequestModel):
    """Changes to a project. Omitted or `null` fields are left unchanged."""

    name: Name | None = Field(default=None, description=NAME_DOC)
    description: Description | None = Field(default=None, description=DESCRIPTION_DOC)
    max_sandboxes: MaxSandboxes | None = Field(default=None, description=MAX_SANDBOXES_DOC)
    requirements_draft_timeout_minutes: DraftTimeout | None = Field(
        default=None, description=DRAFT_TIMEOUT_DOC
    )


class Project(BaseModel):
    """A project: its settings and lifecycle state."""

    id: ProjectId = Field(description="Unique id, assigned by the server.")
    slug: Slug
    name: Name
    description: Description
    state: ProjectState = Field(
        description="Where the project is in its lifecycle. Settled: `active` (ready), "
        "`stopped` (paused until started again), `deleted` (everything it ran and stored is "
        "gone; settings are kept and the slug stays taken). In progress, moving there in the "
        "background: `creating` and `starting` (to `active`), `stopping` (to `stopped`), "
        "`deleting` (to `deleted`). Failed attempts are retried automatically; the state stays "
        "the same and `state_reason` says what is wrong.",
        examples=["active"],
    )
    state_reason: str | None = Field(
        description="Why the project isn't moving on, or what can't be repaired while it is "
        "settled; null when nothing is wrong.",
        examples=["The project's runtime does not start."],
    )
    max_sandboxes: MaxSandboxes
    requirements_draft_timeout_minutes: DraftTimeout
    harness_version: str = Field(
        description="Agent harness version for the project's runtime, as `X.Y.Z`; the "
        "server's configured version at creation.",
        examples=["0.1.0"],
    )
    created_at: Timestamp = Field(description="Creation time (UTC).")
    updated_at: Timestamp = Field(description="Last change (UTC).")


class ProjectList(Page):
    """A paginated collection of projects."""

    items: list[Project] = Field(description="Projects ordered by creation time, newest first.")
