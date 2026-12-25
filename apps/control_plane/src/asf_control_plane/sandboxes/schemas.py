from asf_pagination.params import Page
from pydantic import BaseModel, Field

from asf_control_plane.common import ProjectId, SandboxId, Timestamp
from asf_control_plane.sandbox_status import SandboxPhase


class Sandbox(BaseModel):
    """An isolated environment where agents run commands."""

    project_id: ProjectId = Field(description="Id of the project the sandbox belongs to.")
    id: SandboxId = Field(description="The sandbox's id, unique across all projects.")
    phase: SandboxPhase = Field(
        description="`starting`: not ready yet. `ready`: accepts commands. `stopped`: no longer "
        "running. `failed`: stopped by an error. `unknown`: its state can't be read.",
        examples=["ready"],
    )
    created_at: Timestamp = Field(description="When the sandbox was created (UTC).")


class SandboxList(Page):
    """A paginated collection of sandboxes."""

    items: list[Sandbox] = Field(
        description="Sandboxes, newest first. Pages may repeat or skip one while sandboxes are "
        "added or removed."
    )
