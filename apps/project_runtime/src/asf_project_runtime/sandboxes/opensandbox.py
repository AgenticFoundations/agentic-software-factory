import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from uuid import UUID

import httpx
import structlog
from asf_contracts.sandboxes import PROJECT_KEY
from opensandbox.config import ConnectionConfig
from opensandbox.exceptions import (
    SandboxApiException,
    SandboxConnectionException,
    SandboxException,
    SandboxReadyTimeoutException,
    SandboxTimeoutException,
)
from opensandbox.manager import SandboxManager
from opensandbox.models import SandboxState
from opensandbox.models.execd import Execution, RunCommandOpts
from opensandbox.models.sandboxes import SandboxFilter
from opensandbox.sandbox import Sandbox
from pydantic_ai.workspaces import WorkspaceRef, WorkspaceUnavailableError
from pydantic_ai_harness.opensandbox_sandbox import OpenSandbox, OpenSandboxBackend

from asf_project_runtime.errors import ProjectRuntimeError
from asf_project_runtime.sandboxes.base import (
    MAX_OUTPUT,
    RunResult,
    SandboxRunner,
    SandboxWorkspace,
)
from asf_project_runtime.sandboxes.errors import (
    ProjectHasNoReadySandboxError,
    SandboxCommandFailedError,
    SandboxesNotSetUpError,
    SandboxNotReadyError,
    SandboxServiceRejectedError,
    SandboxServiceUnreachableError,
    SandboxStoppedAnsweringError,
    UnknownSandboxError,
)
from asf_project_runtime.settings import SandboxServiceSettings

log = structlog.stdlib.get_logger(__name__)

# Seconds allowed for finding and connecting to a sandbox, and on top of a command's timeout for
# streaming its result.
GRACE_SECONDS = 10


class OpenSandboxRunner(SandboxRunner):
    def __init__(
        self,
        settings: SandboxServiceSettings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings
        self._transport = transport

    async def run(self, sandbox_id: str | None, command: str, timeout_seconds: int) -> RunResult:
        config, project_id = self._connection(timeout_seconds)
        try:
            async with asyncio.timeout(timeout_seconds + 2 * GRACE_SECONDS):
                sandbox_id = await self._project_sandbox(config, project_id, sandbox_id)
                sandbox = await Sandbox.connect(
                    sandbox_id,
                    connection_config=config,
                    connect_timeout=timedelta(seconds=GRACE_SECONDS),
                )
                try:
                    execution = await sandbox.commands.run(
                        command, opts=RunCommandOpts(timeout=timedelta(seconds=timeout_seconds))
                    )
                finally:
                    await sandbox.close()
        except (TimeoutError, SandboxException) as exc:
            raise self._failure(exc) from exc
        return self._to_result(sandbox_id, execution)

    @asynccontextmanager
    async def workspace(self, sandbox_id: str | None) -> AsyncIterator[SandboxWorkspace]:
        # Bounds each file and status call; a command's stream instead has an idle read limit of at
        # least 30 seconds.
        config, project_id = self._connection(GRACE_SECONDS)
        try:
            async with asyncio.timeout(GRACE_SECONDS):
                picked = await self._project_sandbox(config, project_id, sandbox_id)
        except (TimeoutError, SandboxException) as exc:
            raise self._failure(exc) from exc
        backend: OpenSandboxBackend = OpenSandbox(connection=config).backend(
            WorkspaceRef(provider="opensandbox", id=picked)
        )
        try:
            yield SandboxWorkspace(sandbox_id=picked, backend=backend)
        except SandboxException as exc:
            raise self._failure(exc) from exc
        except WorkspaceUnavailableError as exc:
            # Also raised when the service rejects the key or the attach; the service error behind
            # it says which.
            if isinstance(exc.__cause__, SandboxException):
                raise self._failure(exc.__cause__) from exc
            raise SandboxNotReadyError from exc
        finally:
            await backend.aclose()

    def _connection(self, timeout_seconds: int) -> tuple[ConnectionConfig, UUID]:
        settings = self._settings
        if not (settings.api_url and settings.api_key and settings.project_id):
            raise SandboxesNotSetUpError
        return ConnectionConfig(
            domain=str(settings.api_url),
            api_key=settings.api_key.get_secret_value(),
            headers={"Host": settings.api_host} if settings.api_host else {},
            # Commands go through the service's API, the only address the runtime may reach. The
            # service now prefers its gateway for this; that needs a gateway address runtimes reach.
            use_server_proxy=True,
            request_timeout=timedelta(seconds=timeout_seconds + GRACE_SECONDS),
            transport=self._transport,
        ), settings.project_id

    async def _project_sandbox(
        self, config: ConnectionConfig, project_id: UUID, wanted: str | None
    ) -> str:
        async with await SandboxManager.create(connection_config=config) as manager:
            paged = await manager.list_sandbox_infos(
                SandboxFilter(metadata={PROJECT_KEY: str(project_id)})
            )
        # Every runtime shares one sandbox-service key, so this tag is the only thing keeping
        # projects apart; a server that ignores the filter would return every project's
        # sandboxes. Remove once projects have their own keys.
        owned = [
            info
            for info in sorted(paged.sandbox_infos, key=lambda info: info.created_at)
            if (info.metadata or {}).get(PROJECT_KEY) == str(project_id)
        ]
        ready = [info.id for info in owned if info.status.state == SandboxState.RUNNING]
        if wanted is None:
            if not ready:
                raise ProjectHasNoReadySandboxError
            return ready[0]
        if wanted not in {info.id for info in owned}:
            raise UnknownSandboxError
        if wanted not in ready:
            raise SandboxNotReadyError
        return wanted

    def _failure(self, exc: TimeoutError | SandboxException) -> ProjectRuntimeError:
        if isinstance(exc, SandboxReadyTimeoutException):
            # The budget covers reaching the sandbox's endpoint as well as execd answering,
            # so running out of it means the sandbox is still starting.
            return SandboxNotReadyError()
        if isinstance(exc, (TimeoutError, SandboxTimeoutException)):
            return SandboxStoppedAnsweringError()
        if isinstance(exc, SandboxConnectionException):
            log.warning(
                "sandbox_service_unreachable", log_id="9f2b73", error_type=type(exc).__name__
            )
            return SandboxServiceUnreachableError()
        if isinstance(exc, SandboxApiException) and exc.status_code == httpx.codes.NOT_FOUND:
            # The sandbox stopped between being listed and being reached.
            return SandboxNotReadyError()
        return self._rejected(exc)

    def _rejected(self, exc: SandboxException) -> SandboxServiceRejectedError:
        # Type and status only: messages can echo the command.
        log.warning(
            "sandbox_service_rejected",
            log_id="b71e04",
            error_type=type(exc).__name__,
            status_code=getattr(exc, "status_code", None),
        )
        return SandboxServiceRejectedError()

    def _to_result(self, sandbox_id: str, execution: Execution) -> RunResult:
        timed_out = execution.error is not None and execution.error.name == "CommandTimeout"
        exit_code = execution.exit_code
        if not timed_out and exit_code is None:
            # The command never ran: there is no exit status to report.
            log.warning("sandbox_command_failed", log_id="e29c6a")
            raise SandboxCommandFailedError
        return RunResult(
            sandbox_id=sandbox_id,
            timed_out=timed_out,
            exit_code=None if timed_out else exit_code,
            stdout="".join(m.text for m in execution.logs.stdout)[:MAX_OUTPUT],
            stderr="".join(m.text for m in execution.logs.stderr)[:MAX_OUTPUT],
        )
