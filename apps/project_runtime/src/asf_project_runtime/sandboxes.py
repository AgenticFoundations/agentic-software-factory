import asyncio
from datetime import timedelta
from functools import lru_cache
from typing import Annotated
from uuid import UUID

import httpx
import structlog
from asf_contracts.sandboxes import PROJECT_KEY
from fastapi import APIRouter, Depends, HTTPException
from opensandbox.config import ConnectionConfig
from opensandbox.exceptions import SandboxConnectionException, SandboxException
from opensandbox.manager import SandboxManager
from opensandbox.models.execd import Execution, RunCommandOpts
from opensandbox.models.sandboxes import SandboxFilter
from opensandbox.sandbox import Sandbox
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

log = structlog.stdlib.get_logger(__name__)

# Characters returned per stream, so one command can't flood the caller (or a prompt later).
MAX_OUTPUT = 64 * 1024
# Below the control plane forward's 300-second read timeout, so the answer always gets through.
MAX_TIMEOUT_SECONDS = 240
# Seconds past the command's timeout before the runtime stops waiting on a silent sandbox.
GRACE_SECONDS = 10


class SandboxServiceSettings(BaseSettings):
    """The sandbox service and the project the runtime serves; all unset outside a project."""

    # No input in errors: a missing field would otherwise print the key next to it.
    model_config = SettingsConfigDict(env_prefix="ASF_SANDBOX_", hide_input_in_errors=True)

    api_url: HttpUrl | None = None
    api_key: SecretStr | None = None
    # The Host header to send when the API sits behind an ingress that routes by host name and is
    # reached by another address (development).
    api_host: str | None = None
    project_id: UUID | None = Field(default=None, validation_alias="ASF_PROJECT_ID")


class RunRequest(BaseModel):
    """A bash command to run in one of the project's sandboxes."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"command": "echo hello", "timeout_seconds": 60}]},
    )

    command: str = Field(min_length=1, max_length=10_000, description="Run with `bash -c`.")
    sandbox: str | None = Field(
        default=None,
        max_length=64,
        description="Id of the sandbox to run it in, as listed for the project. Omitted: the "
        "project's oldest sandbox.",
    )
    timeout_seconds: int = Field(
        default=60,
        ge=1,
        le=MAX_TIMEOUT_SECONDS,
        description="The command and everything it started are stopped after this long.",
    )


class RunResponse(BaseModel):
    """How the command ended and what it printed."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "sandbox": "6cbe5d2f-18e0-432d-acc5-78a844597e39",
                    "timed_out": False,
                    "exit_code": 0,
                    "stdout": "hello\n",
                    "stderr": "",
                }
            ]
        }
    )

    sandbox: str = Field(description="Id of the sandbox it ran in.")
    timed_out: bool = Field(description="Whether it was stopped at its timeout.")
    exit_code: int | None = Field(description="The command's exit code; null when it timed out.")
    stdout: str = Field(
        description=f"Standard output, cut after {MAX_OUTPUT} characters; what it printed "
        "before its timeout when it timed out."
    )
    stderr: str = Field(description=f"Standard error, cut after {MAX_OUTPUT} characters.")


@lru_cache
def get_sandbox_settings() -> SandboxServiceSettings:
    return SandboxServiceSettings()


def connection(
    settings: SandboxServiceSettings,
    timeout_seconds: int,
    transport: httpx.AsyncBaseTransport | None,
) -> tuple[ConnectionConfig, UUID]:
    if not (settings.api_url and settings.api_key and settings.project_id):
        raise HTTPException(409, "The project has no sandboxes yet.")
    return ConnectionConfig(
        domain=str(settings.api_url),
        api_key=settings.api_key.get_secret_value(),
        headers={"Host": settings.api_host} if settings.api_host else {},
        # Commands go through the service's API, the only address the runtime may reach. The
        # service now prefers its gateway for this; that needs a gateway address runtimes reach.
        use_server_proxy=True,
        request_timeout=timedelta(seconds=timeout_seconds + GRACE_SECONDS),
        transport=transport,
    ), settings.project_id


async def project_sandbox(config: ConnectionConfig, project_id: UUID, wanted: str | None) -> str:
    async with await SandboxManager.create(connection_config=config) as manager:
        paged = await manager.list_sandbox_infos(
            SandboxFilter(metadata={PROJECT_KEY: str(project_id)}, states=["Running"])
        )
    ids = [info.id for info in sorted(paged.sandbox_infos, key=lambda info: info.created_at)]
    if not ids:
        raise HTTPException(409, "The project has no sandboxes yet.")
    if wanted is None:
        return ids[0]
    if wanted not in ids:
        raise HTTPException(404, "The project has no sandbox with this id.")
    return wanted


def to_response(sandbox_id: str, execution: Execution) -> RunResponse:
    timed_out = execution.error is not None and execution.error.name == "CommandTimeout"
    exit_code = execution.exit_code
    if exit_code is None and execution.error is not None:
        exit_code = execution.error.exit_code
    if not timed_out and exit_code is None:
        # The command never ran: there is no exit status to report.
        log.warning("sandbox_command_failed", log_id="e29c6a")
        raise HTTPException(502, "The sandbox could not run the command.")
    return RunResponse(
        sandbox=sandbox_id,
        timed_out=timed_out,
        exit_code=None if timed_out else exit_code,
        stdout="".join(m.text for m in execution.logs.stdout)[:MAX_OUTPUT],
        stderr="".join(m.text for m in execution.logs.stderr)[:MAX_OUTPUT],
    )


async def run_in_sandbox(
    settings: SandboxServiceSettings,
    wanted: str | None,
    command: str,
    timeout_seconds: int,
    transport: httpx.AsyncBaseTransport | None = None,
) -> RunResponse:
    config, project_id = connection(settings, timeout_seconds, transport)
    try:
        async with asyncio.timeout(timeout_seconds + 2 * GRACE_SECONDS):
            sandbox_id = await project_sandbox(config, project_id, wanted)
            sandbox = await Sandbox.connect(
                sandbox_id, connection_config=config, skip_health_check=True
            )
            try:
                execution = await sandbox.commands.run(
                    command, opts=RunCommandOpts(timeout=timedelta(seconds=timeout_seconds))
                )
            finally:
                await sandbox.close()
    except TimeoutError as exc:
        raise HTTPException(504, "The sandbox stopped answering.") from exc
    except SandboxConnectionException as exc:
        log.warning("sandbox_unreachable", log_id="9f2b73", error_type=type(exc).__name__)
        raise HTTPException(503, "The sandbox can't be reached; try again later.") from exc
    except SandboxException as exc:
        # Type only: messages can echo the command.
        log.warning("sandbox_refused", log_id="b71e04", error_type=type(exc).__name__)
        raise HTTPException(502, "The sandbox refused the command.") from exc
    return to_response(sandbox_id, execution)


def get_sandbox_transport() -> httpx.AsyncBaseTransport | None:
    return None


router = APIRouter()


@router.post(
    "/run",
    summary="Run a command in a sandbox",
    description="Runs one bash command in one of the project's sandboxes and returns how it "
    "ended. Temporary, for testing sandbox access until agents have tools.",
    responses={
        200: {"description": "The command ran or timed out; a failing command still answers 200."},
        404: {"description": "The project has no sandbox with this id."},
        409: {"description": "The project has no sandboxes yet (or is stopped)."},
        502: {"description": "The sandbox refused or could not run the command."},
        503: {"description": "The sandbox can't be reached; retry later."},
        504: {"description": "The sandbox stopped answering before the command ended."},
    },
)
async def run_command(
    body: RunRequest,
    settings: Annotated[SandboxServiceSettings, Depends(get_sandbox_settings)],
    transport: Annotated[httpx.AsyncBaseTransport | None, Depends(get_sandbox_transport)],
) -> RunResponse:
    return await run_in_sandbox(
        settings, body.sandbox, body.command, body.timeout_seconds, transport
    )
