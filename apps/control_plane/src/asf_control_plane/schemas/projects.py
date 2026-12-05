from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

PROJECT_ID_PATTERN = r"^[a-z0-9]([a-z0-9-]{0,38}[a-z0-9])?$"  # a valid namespace suffix
ProjectId = Annotated[str, StringConstraints(pattern=PROJECT_ID_PATTERN)]


class ProjectCreate(BaseModel):
    """A new project: its own namespace with sandboxes, network rules and limits."""

    project_id: ProjectId = Field(
        description="Lowercase letters, digits and dashes (max 40). Namespace: `asf-<id>`.",
        examples=["demo"],
    )
    max_sandboxes: int = Field(
        default=1,
        ge=1,
        le=10,
        description="How many sandboxes the project may run at once (one per agent).",
        examples=[1],
    )


class ProjectResponse(BaseModel):
    """A created project."""

    project_id: str = Field(description="The project's id.", examples=["demo"])
    namespace: str = Field(description="Its Kubernetes namespace.", examples=["asf-demo"])
    max_sandboxes: int = Field(description="Sandbox limit, enforced by a quota.", examples=[1])


class SandboxResponse(BaseModel):
    """One sandbox (a pod in the project's namespace)."""

    name: str = Field(description="Pod name; use it to exec.", examples=["sandbox-7xk2p"])
    phase: str = Field(description="Kubernetes pod phase.", examples=["Running"])


class SandboxList(BaseModel):
    """The project's sandboxes, sorted by name."""

    sandboxes: list[SandboxResponse] = Field(
        description="Sandboxes in the project.",
        examples=[[{"name": "sandbox-7xk2p", "phase": "Running"}]],
    )
