from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from uuid import UUID

import httpx
import structlog
from asf_contracts.sandboxes import PROJECT_KEY
from opensandbox.config.connection_sync import ConnectionConfigSync
from opensandbox.exceptions import SandboxConnectionException, SandboxException
from opensandbox.models.sandboxes import SandboxFilter, SandboxInfo
from opensandbox.sync import SandboxManagerSync, SandboxSync
from pydantic import HttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from asf_control_plane.pagination import InvalidCursorError
from asf_control_plane.resources.interface import ProjectRef
from asf_control_plane.sandbox_status import (
    SandboxPhase,
    SandboxServiceRejectedError,
    SandboxServiceUnavailableError,
    SandboxStatus,
)

log = structlog.stdlib.get_logger(__name__)

# Marks every sandbox ASF manages, so all of them can be listed at once.
MANAGED_BY = "asf-managed-by"
PAGE_SIZE = 100
# Creating a sandbox waits until it is ready, image pull included.
READY_TIMEOUT = timedelta(seconds=120)
LIVE_STATES = {"Pending", "Running"}
PHASES: dict[str, SandboxPhase] = {
    "Pending": "starting",
    "Running": "ready",
    "Pausing": "stopped",
    "Paused": "stopped",
    "Stopping": "stopped",
    "Terminated": "stopped",
    "Failed": "failed",
}


class SandboxServiceSettings(BaseSettings):
    """The sandbox service (OpenSandbox): its lifecycle API, and what sandboxes run."""

    # No input in errors: a missing field would otherwise print the key next to it.
    model_config = SettingsConfigDict(env_prefix="ASF_SANDBOX_", hide_input_in_errors=True)

    api_url: HttpUrl
    api_key: SecretStr
    # The Host header to send when the API sits behind an ingress that routes by host name and is
    # reached by another address (development).
    api_host: str | None = None
    image: str = "python:3.12-slim"
    cpu: str = "500m"
    memory: str = "1Gi"


@contextmanager
def translate_errors() -> Iterator[None]:
    # Type only: error messages can echo request details.
    try:
        yield
    except SandboxConnectionException as exc:
        log.warning("sandbox_service_unreachable", log_id="a40d5b", error_type=type(exc).__name__)
        raise SandboxServiceUnavailableError from exc
    except SandboxException as exc:
        log.warning("sandbox_service_rejected", log_id="7c3e91", error_type=type(exc).__name__)
        raise SandboxServiceRejectedError from exc


def to_status(info: SandboxInfo) -> SandboxStatus:
    return SandboxStatus(
        project_id=UUID((info.metadata or {})[PROJECT_KEY]),
        name=info.id,
        phase=PHASES.get(info.status.state, "unknown"),
        created_at=info.created_at,
    )


def page_number(cursor: str | None) -> int:
    if cursor is None:
        return 1
    if not cursor.isdigit() or int(cursor) < 1:
        raise InvalidCursorError
    return int(cursor)


class OpenSandbox:
    """Each project's sandboxes, kept by the sandbox service and tagged with the project's id."""

    def __init__(
        self, settings: SandboxServiceSettings, transport: httpx.BaseTransport | None = None
    ) -> None:
        self._settings = settings
        self._config = ConnectionConfigSync(
            domain=str(settings.api_url),
            api_key=settings.api_key.get_secret_value(),
            headers={"Host": settings.api_host} if settings.api_host else {},
            transport=transport,
        )
        self._manager = SandboxManagerSync.create(connection_config=self._config)

    def _sandboxes(self, metadata: dict[str, str]) -> list[SandboxInfo]:
        infos: list[SandboxInfo] = []
        page = 1
        while True:
            paged = self._manager.list_sandbox_infos(
                SandboxFilter(metadata=metadata, page=page, page_size=PAGE_SIZE)
            )
            infos += paged.sandbox_infos
            if not paged.pagination.has_next_page:
                return infos
            page += 1

    def _create(self, project: ProjectRef) -> None:
        sandbox = SandboxSync.create(
            self._settings.image,
            # Kept until the project stops or is deleted, never expired by the service.
            timeout=None,
            ready_timeout=READY_TIMEOUT,
            entrypoint=["sleep", "infinity"],
            resource={"cpu": self._settings.cpu, "memory": self._settings.memory},
            metadata={PROJECT_KEY: str(project.id), MANAGED_BY: "asf"},
            connection_config=self._config,
            # The check reaches into the sandbox, which only the project's runtime ever does.
            skip_health_check=True,
        )
        sandbox.close()
        log.info("sandbox_created", log_id="5e81c2", project_id=str(project.id))

    def ensure_sandboxes(self, project: ProjectRef) -> None:
        with translate_errors():
            live: list[SandboxInfo] = []
            for info in self._sandboxes({PROJECT_KEY: str(project.id)}):
                # Failed or stopped ones are replaced rather than repaired.
                if info.status.state in LIVE_STATES:
                    live.append(info)
                else:
                    self._manager.kill_sandbox(info.id)
            live.sort(key=lambda info: info.created_at)
            for extra in live[project.sandbox_count :]:
                self._manager.kill_sandbox(extra.id)
            for _ in range(project.sandbox_count - len(live)):
                self._create(project)

    def remove_sandboxes(self, project: ProjectRef) -> None:
        with translate_errors():
            for info in self._sandboxes({PROJECT_KEY: str(project.id)}):
                self._manager.kill_sandbox(info.id)

    def list_sandboxes(
        self, project_id: UUID | None, limit: int, cursor: str | None
    ) -> tuple[list[SandboxStatus], str | None]:
        page = page_number(cursor)
        metadata = {PROJECT_KEY: str(project_id)} if project_id else {MANAGED_BY: "asf"}
        with translate_errors():
            paged = self._manager.list_sandbox_infos(
                SandboxFilter(metadata=metadata, page=page, page_size=limit)
            )
        next_cursor = str(page + 1) if paged.pagination.has_next_page else None
        return [to_status(info) for info in paged.sandbox_infos], next_cursor
