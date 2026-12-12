import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from uuid import UUID

import httpx
import structlog
from asf_contracts.sandboxes import PROJECT_KEY
from opensandbox.config.connection_sync import ConnectionConfigSync
from opensandbox.exceptions import (
    SandboxApiException,
    SandboxConnectionException,
    SandboxException,
    SandboxTimeoutException,
)
from opensandbox.models import SandboxState
from opensandbox.models.sandboxes import SandboxFilter, SandboxInfo
from opensandbox.sync import SandboxManagerSync, SandboxSync
from opensandbox.transport import RetryPolicy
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
# The SDK logs upstream error bodies at warning level; failures are logged here by kind instead.
logging.getLogger("opensandbox").setLevel(logging.ERROR)

# Marks every sandbox ASF manages, so all of them can be listed at once.
MANAGED_BY = "asf-managed-by"
PAGE_SIZE = 100
# Creating a sandbox waits until the service has given it an address, not until it runs.
READY_TIMEOUT = timedelta(seconds=120)
# Bounds every other call, retries included, so a slow service can't hold up the reconciler,
# which serves every project in turn.
REQUEST_TIMEOUT = timedelta(seconds=30)
RETRY_DEADLINE = timedelta(seconds=60)
LIVE_STATES = {SandboxState.PENDING, SandboxState.RUNNING}
# Already on their way out: killing them again would only race with the service.
LEAVING_STATES = {SandboxState.STOPPING, SandboxState.TERMINATED}
PHASES: dict[str, SandboxPhase] = {
    SandboxState.PENDING: "starting",
    SandboxState.RUNNING: "ready",
    SandboxState.PAUSING: "stopped",
    SandboxState.PAUSED: "stopped",
    SandboxState.STOPPING: "stopped",
    SandboxState.TERMINATED: "stopped",
    SandboxState.FAILED: "failed",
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
    # Type and status only: error messages can echo request details.
    try:
        yield
    except (SandboxConnectionException, SandboxTimeoutException) as exc:
        log.warning("sandbox_service_unreachable", log_id="a40d5b", error_type=type(exc).__name__)
        raise SandboxServiceUnavailableError from exc
    except SandboxException as exc:
        log.warning(
            "sandbox_service_rejected",
            log_id="7c3e91",
            error_type=type(exc).__name__,
            status_code=getattr(exc, "status_code", None),
        )
        raise SandboxServiceRejectedError from exc


def owner(info: SandboxInfo) -> UUID | None:
    try:
        return UUID((info.metadata or {}).get(PROJECT_KEY, ""))
    except ValueError:
        return None


def to_status(info: SandboxInfo, project_id: UUID) -> SandboxStatus:
    return SandboxStatus(
        project_id=project_id,
        id=info.id,
        phase=PHASES.get(info.status.state, "unknown"),
        created_at=info.created_at,
    )


def page_number(cursor: str | None) -> int:
    if cursor is None:
        return 1
    if not (cursor.isascii() and cursor.isdecimal()) or int(cursor) < 1:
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
            request_timeout=REQUEST_TIMEOUT,
            retry_policy=RetryPolicy(overall_deadline=RETRY_DEADLINE),
            transport=transport,
        )
        self._manager = SandboxManagerSync.create(connection_config=self._config)

    def _sandboxes(self, project: ProjectRef) -> list[SandboxInfo]:
        infos: list[SandboxInfo] = []
        page = 1
        while True:
            paged = self._manager.list_sandbox_infos(
                SandboxFilter(
                    metadata={PROJECT_KEY: str(project.id)}, page=page, page_size=PAGE_SIZE
                )
            )
            # Checked here too, so a filter the service drops never reaches another project's.
            infos += [info for info in paged.sandbox_infos if owner(info) == project.id]
            if not paged.pagination.has_next_page:
                return infos
            page += 1

    def _kill(self, info: SandboxInfo) -> None:
        try:
            self._manager.kill_sandbox(info.id)
        except SandboxApiException as exc:
            # Gone already, which is what was asked for.
            if exc.status_code != httpx.codes.NOT_FOUND:
                raise

    def _create(self, project: ProjectRef) -> None:
        sandbox = SandboxSync.create(
            self._settings.image,
            # Kept until the project stops or is deleted, never expired by the service.
            timeout=None,
            ready_timeout=READY_TIMEOUT,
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
            for info in self._sandboxes(project):
                if info.status.state in LIVE_STATES:
                    live.append(info)
                # Failed or paused ones are replaced rather than repaired.
                elif info.status.state not in LEAVING_STATES:
                    self._kill(info)
            live.sort(key=lambda info: info.created_at)
            for extra in live[project.sandbox_count :]:
                self._kill(extra)
            for _ in range(project.sandbox_count - len(live)):
                self._create(project)

    def list_sandboxes(
        self, project_id: UUID | None, limit: int, cursor: str | None
    ) -> tuple[list[SandboxStatus], str | None]:
        page = page_number(cursor)
        metadata = {PROJECT_KEY: str(project_id)} if project_id else {MANAGED_BY: "asf"}
        with translate_errors():
            paged = self._manager.list_sandbox_infos(
                SandboxFilter(metadata=metadata, page=page, page_size=limit)
            )
        statuses = [
            to_status(info, found)
            for info in paged.sandbox_infos
            if (found := owner(info)) is not None and project_id in (None, found)
        ]
        next_cursor = str(page + 1) if paged.pagination.has_next_page else None
        return statuses, next_cursor
