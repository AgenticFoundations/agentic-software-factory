from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from asf_control_plane.errors import ControlPlaneError


@dataclass(frozen=True)
class ProjectRef:
    id: UUID
    slug: str


class Resources(Protocol):
    def ensure(self, project: ProjectRef) -> None:
        """Idempotent: creates what is missing. A name another project holds is a conflict."""

    def remove(self, project: ProjectRef) -> None:
        """Missing resources, or ones owned by another project, are left alone."""


class ResourcesConflictError(ControlPlaneError):
    status = 409
    detail = "The name is already used by other resources."


class ResourcesRejectedError(ControlPlaneError):
    status = 502
    detail = "The project's resources could not be set up or removed."


class ResourcesUnavailableError(ControlPlaneError):
    status = 503
    detail = "Project resources are temporarily unavailable. Try again later."
