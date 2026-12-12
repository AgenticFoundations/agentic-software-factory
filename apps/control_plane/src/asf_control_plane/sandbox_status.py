from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from asf_control_plane.errors import ControlPlaneError

SandboxPhase = Literal["starting", "ready", "stopped", "failed", "unknown"]


@dataclass(frozen=True)
class SandboxStatus:
    project_id: UUID
    name: str
    phase: SandboxPhase
    created_at: datetime


class SandboxStatusReader(Protocol):
    def list_sandboxes(
        self, project_id: UUID | None, limit: int, cursor: str | None
    ) -> tuple[list[SandboxStatus], str | None]:
        """A page of the project's sandboxes as they are now, or every project's when None.

        Reads and changes nothing, so requests may use it.
        """
        ...


class SandboxServiceRejectedError(ControlPlaneError):
    status = 502
    detail = "The sandbox service rejected the request."


class SandboxServiceUnavailableError(ControlPlaneError):
    status = 503
    detail = "The sandbox service is temporarily unavailable."
