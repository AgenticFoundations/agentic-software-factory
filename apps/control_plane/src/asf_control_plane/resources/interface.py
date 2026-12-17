from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from asf_contracts.agents import PublishedAgent
from asf_contracts.policies import PermissionPolicy

from asf_control_plane.errors import ControlPlaneError


@dataclass(frozen=True)
class ProjectRef:
    id: UUID
    slug: str
    harness_version: str
    # The agents its runtime serves, ordered by name.
    agents: tuple[PublishedAgent, ...]
    # Every permission policy; the same for every project.
    permission_policies: tuple[PermissionPolicy, ...]
    # How many sandboxes it should have: its `max_sandboxes` while active, none otherwise.
    sandbox_count: int


class Resources(Protocol):
    def ensure(self, project: ProjectRef) -> bool:
        """True once everything is in place and running; False while the runtime is still starting.

        Idempotent: creates what is missing. A name another project holds is a conflict.
        """
        ...

    def remove(self, project: ProjectRef) -> bool:
        """True once nothing of the project is left; resources another project owns are kept."""
        ...


class SandboxProvider(Protocol):
    def ensure_sandboxes(self, project: ProjectRef) -> None:
        """Exactly the project's `sandbox_count` sandboxes, creating or removing the difference.

        Idempotent; a sandbox removed by other means is recreated.
        """
        ...


class ResourcesConflictError(ControlPlaneError):
    status = 409
    detail = "The project's name is already used by resources outside ASF."


class ResourcesRejectedError(ControlPlaneError):
    status = 502
    detail = "The project's resources could not be set up or removed."


class ResourcesNotStartingError(ControlPlaneError):
    status = 502
    detail = "The project's runtime does not start."


class ResourcesUnavailableError(ControlPlaneError):
    status = 503
    detail = "Project resources are temporarily unavailable."
