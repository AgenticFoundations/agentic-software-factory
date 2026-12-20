import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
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
from opensandbox.models.sandboxes import SandboxFilter, SandboxInfo
from pydantic_ai.workspaces import (
    CommandResult,
    FileEntry,
    SupportsCommands,
    SupportsFilesystem,
    WorkspaceBackend,
    WorkspaceCommand,
    WorkspaceError,
    WorkspaceRef,
    WorkspaceUnavailableError,
)
from pydantic_ai_harness.opensandbox_sandbox import OpenSandbox, OpenSandboxBackend

from asf_project_runtime.errors import ProjectRuntimeError
from asf_project_runtime.sandboxes.base import SandboxRunner
from asf_project_runtime.sandboxes.errors import (
    ProjectHasNoReadySandboxError,
    SandboxesNotSetUpError,
    SandboxNotReadyError,
    SandboxServiceRejectedError,
    SandboxServiceUnreachableError,
    SandboxStoppedAnsweringError,
    SandboxStoppedError,
)
from asf_project_runtime.settings import SandboxServiceSettings

log = structlog.stdlib.get_logger(__name__)

# Finding a sandbox takes a few small calls; a service slower than this has stopped answering.
FIND_SECONDS = 10
PAGE_SIZE = 100
WORKING_DIR = "/workspace"
PROVIDER = "opensandbox"


class OpenSandboxRunner(SandboxRunner):
    def __init__(
        self,
        settings: SandboxServiceSettings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings
        self._transport = transport

    def workspace(self, last_used: WorkspaceRef | None) -> "ProjectSandboxBackend | None":
        if last_used is not None and last_used.provider != PROVIDER:
            return None
        return ProjectSandboxBackend(self._settings, last_used, self._transport)


# Found and attached on first use, so a run starts whatever state the sandboxes are in; a failure
# reaches only the tool call that hit it, as an error the model reads.
class ProjectSandboxBackend(WorkspaceBackend, SupportsCommands, SupportsFilesystem):
    def __init__(
        self,
        settings: SandboxServiceSettings,
        last_used: WorkspaceRef | None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings
        self._last_used = last_used
        self._transport = transport
        self._backend: OpenSandboxBackend | None = None
        self._lock = asyncio.Lock()

    @property
    def ref(self) -> WorkspaceRef | None:
        return self._backend.ref if self._backend is not None else self._last_used

    async def working_dir(self) -> str:
        # Told to the model with its instructions, before any tool call, so it's known without a
        # sandbox.
        return WORKING_DIR

    async def run(
        self,
        command: WorkspaceCommand,
        *,
        shell: bool = False,
        env: Mapping[str, str] | None = None,
        timeout: float | None = None,
    ) -> CommandResult:
        return await self._call(
            lambda backend: backend.run(command, shell=shell, env=env, timeout=timeout)
        )

    async def read_bytes(self, path: str) -> bytes:
        return await self._call(lambda backend: backend.read_bytes(path))

    async def write_bytes(self, path: str, data: bytes) -> None:
        await self._call(lambda backend: backend.write_bytes(path, data))

    async def stat(self, path: str) -> FileEntry:
        return await self._call(lambda backend: backend.stat(path))

    async def list_dir(self, path: str) -> Sequence[FileEntry]:
        return await self._call(lambda backend: backend.list_dir(path))

    async def make_dir(self, path: str) -> None:
        await self._call(lambda backend: backend.make_dir(path))

    async def remove(self, path: str) -> None:
        await self._call(lambda backend: backend.remove(path))

    async def exists(self, path: str) -> bool:
        return await self._call(lambda backend: backend.exists(path))

    async def aclose(self) -> None:
        if self._backend is not None:
            await self._backend.aclose()

    async def _call[T](self, operation: Callable[[OpenSandboxBackend], Awaitable[T]]) -> T:
        try:
            backend = await self._attached()
        except ProjectRuntimeError as exc:
            raise WorkspaceError(exc.detail) from exc
        try:
            return await operation(backend)
        except WorkspaceUnavailableError as exc:
            # The library ends the run on this one; here only the call fails, and the next one
            # looks for a sandbox again. Also raised for a rejected key or attach; the cause tells
            # which.
            await self._forget(backend)
            cause = exc.__cause__
            failure = _failure(cause) if isinstance(cause, SandboxException) else _stopped(exc)
            raise WorkspaceError(failure.detail) from exc
        except SandboxException as exc:
            raise WorkspaceError(_failure(exc).detail) from exc

    async def _forget(self, backend: OpenSandboxBackend) -> None:
        async with self._lock:
            if self._backend is backend:
                self._backend = None
        await backend.aclose()

    async def _attached(self) -> OpenSandboxBackend:
        # Tools may run at once; only the first looks for the sandbox.
        async with self._lock:
            if self._backend is None:
                config, project_id = self._connection()
                try:
                    async with asyncio.timeout(FIND_SECONDS):
                        picked = await _project_sandbox(
                            config, project_id, self._last_used.id if self._last_used else None
                        )
                except (TimeoutError, SandboxException) as exc:
                    raise _failure(exc) from exc
                self._backend = OpenSandbox(connection=config, working_dir=WORKING_DIR).backend(
                    WorkspaceRef(provider=PROVIDER, id=picked)
                )
            return self._backend

    def _connection(self) -> tuple[ConnectionConfig, UUID]:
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
            transport=self._transport,
        ), settings.project_id


async def _project_sandbox(
    config: ConnectionConfig, project_id: UUID, last_used: str | None
) -> str:
    infos: list[SandboxInfo] = []
    async with await SandboxManager.create(connection_config=config) as manager:
        page = 1
        while True:
            paged = await manager.list_sandbox_infos(
                SandboxFilter(
                    metadata={PROJECT_KEY: str(project_id)}, page=page, page_size=PAGE_SIZE
                )
            )
            infos += paged.sandbox_infos
            if not paged.pagination.has_next_page:
                break
            page += 1
    # Every runtime shares one sandbox-service key, so this tag is the only thing keeping
    # projects apart; a server that ignores the filter would return every project's
    # sandboxes. Remove once projects have their own keys.
    owned = [
        info
        for info in sorted(infos, key=lambda info: info.created_at)
        if (info.metadata or {}).get(PROJECT_KEY) == str(project_id)
    ]
    ready = [info.id for info in owned if info.status.state == SandboxState.RUNNING]
    # The conversation's own sandbox still has its files; once it's gone, any of the project's does.
    if last_used in ready:
        return last_used
    if not ready:
        raise ProjectHasNoReadySandboxError
    return ready[0]


def _failure(exc: TimeoutError | SandboxException) -> ProjectRuntimeError:
    if isinstance(exc, SandboxReadyTimeoutException):
        # The budget covers reaching the sandbox's endpoint as well as execd answering,
        # so running out of it means the sandbox is still starting.
        return SandboxNotReadyError()
    if isinstance(exc, (TimeoutError, SandboxTimeoutException)):
        return SandboxStoppedAnsweringError()
    if isinstance(exc, SandboxConnectionException):
        log.warning("sandbox_service_unreachable", log_id="9f2b73", error_type=type(exc).__name__)
        return SandboxServiceUnreachableError()
    if isinstance(exc, SandboxApiException) and exc.status_code == httpx.codes.NOT_FOUND:
        # The sandbox stopped between being listed and being reached.
        return SandboxNotReadyError()
    return _rejected(exc)


def _stopped(exc: WorkspaceUnavailableError) -> SandboxStoppedError:
    # Killed or replaced while in use, or its execd is too old to use: logged, so a sandbox that
    # never works shows up.
    log.warning("sandbox_stopped", log_id="e3b8d1", error_type=type(exc).__name__)
    return SandboxStoppedError()


def _rejected(exc: SandboxException) -> SandboxServiceRejectedError:
    # Type and status only: messages can echo the command.
    log.warning(
        "sandbox_service_rejected",
        log_id="b71e04",
        error_type=type(exc).__name__,
        status_code=getattr(exc, "status_code", None),
    )
    return SandboxServiceRejectedError()
