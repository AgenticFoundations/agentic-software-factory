import asyncio
import logging
import os
from functools import lru_cache
from typing import Annotated, Self

import aiohttp
import structlog
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from swerex.exceptions import CommandTimeoutError, SwerexException
from swerex.runtime.abstract import Command
from swerex.runtime.remote import RemoteRuntime

log = structlog.stdlib.get_logger(__name__)

# The pool's Service and the helper's port in the project's namespace; a sandbox answers at
# http://<name>.sandbox:8000.
POOL_SERVICE = "sandbox"
HELPER_PORT = 8000
# Characters kept per stream: one command can't fill the runtime's memory.
MAX_OUTPUT = 64 * 1024
# Seconds past the command's timeout before the runtime stops waiting on a sandbox that went silent.
GRACE_SECONDS = 10
DEVELOPMENT_ONLY = "ASF_SANDBOX_URL is for development, outside the cluster, only."

# The client logs failed requests with the sandbox's traceback, which can echo the command and its
# output; failures are logged here by kind instead.
quiet = logging.getLogger(f"{__name__}.client")
quiet.disabled = True


class SandboxSettings(BaseSettings):
    # No input in errors: a missing field would otherwise print the token next to it.
    model_config = SettingsConfigDict(env_prefix="ASF_SANDBOX_", hide_input_in_errors=True)

    # Shared with the project's sandboxes; unset until the project has them.
    token: SecretStr | None = None
    # Development: the one sandbox on the host that every command goes to. Unset, each sandbox
    # is reached by its name in the project.
    url: str | None = None

    @model_validator(mode="after")
    def only_outside_the_cluster(self) -> Self:
        # In a cluster it would send every project's commands to one sandbox.
        if self.url and os.environ.get("KUBERNETES_SERVICE_HOST"):
            raise ValueError(DEVELOPMENT_ONLY)
        return self


class RunRequest(BaseModel):
    """A bash command to run in one of the project's sandboxes."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"command": "echo hello", "timeout_seconds": 60}]},
    )

    command: str = Field(
        min_length=1, max_length=10_000, description="Run with `bash -c` in the workspace."
    )
    sandbox: str = Field(
        default="sandbox-0",
        pattern=r"^sandbox-[0-9]$",
        description="Name of the sandbox to run it in, `sandbox-0` to `sandbox-9`.",
    )
    timeout_seconds: int = Field(
        default=60, ge=1, le=300, description="The command is stopped after this long."
    )


class RunResult(BaseModel):
    """How the command ended and what it printed."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "sandbox": "sandbox-0",
                    "timed_out": False,
                    "exit_code": 0,
                    "stdout": "hello\n",
                    "stderr": "",
                }
            ]
        }
    )

    sandbox: str = Field(description="Name of the sandbox it ran in.")
    timed_out: bool = Field(description="Whether it was stopped at its timeout.")
    exit_code: int | None = Field(description="The command's exit code; null when it timed out.")
    stdout: str = Field(
        description=f"Standard output, cut after {MAX_OUTPUT} characters; empty when it timed out."
    )
    stderr: str = Field(
        description=f"Standard error, cut after {MAX_OUTPUT} characters; empty when it timed out."
    )


def sandbox_url(settings: SandboxSettings, name: str) -> str:
    return settings.url or f"http://{name}.{POOL_SERVICE}:{HELPER_PORT}"


class Sandboxes:
    """Runs commands in the project's sandboxes through the helper each one runs."""

    def __init__(self, settings: SandboxSettings) -> None:
        self._settings = settings

    async def run(self, name: str, command: str, timeout_seconds: int) -> RunResult:
        if self._settings.token is None:
            raise HTTPException(409, "The project has no sandboxes yet.")
        helper = RemoteRuntime(
            host=sandbox_url(self._settings, name),
            auth_token=self._settings.token.get_secret_value(),
            logger=quiet,
        )
        request = Command(command=["bash", "-c", command], timeout=timeout_seconds)
        try:
            response = await asyncio.wait_for(
                helper.execute(request), timeout_seconds + GRACE_SECONDS
            )
        # First: the command's own timeout is also a TimeoutError.
        except CommandTimeoutError:
            return RunResult(sandbox=name, timed_out=True, exit_code=None, stdout="", stderr="")
        except TimeoutError as exc:
            raise HTTPException(504, "The sandbox stopped answering.") from exc
        except aiohttp.ClientResponseError as exc:
            log.warning("sandbox_refused", log_id="3f8b1d", status_code=exc.status)
            raise HTTPException(502, "The sandbox refused the command.") from exc
        except aiohttp.ClientError as exc:
            log.warning("sandbox_unreachable", log_id="a62c90", error_type=type(exc).__name__)
            raise HTTPException(503, "The sandbox can't be reached; try again later.") from exc
        except SwerexException as exc:
            log.warning("sandbox_failed", log_id="d1e457", error_type=type(exc).__name__)
            raise HTTPException(502, "The sandbox could not run the command.") from exc
        return RunResult(
            sandbox=name,
            timed_out=False,
            exit_code=response.exit_code,
            stdout=response.stdout[:MAX_OUTPUT],
            stderr=response.stderr[:MAX_OUTPUT],
        )


@lru_cache
def get_sandboxes() -> Sandboxes:
    return Sandboxes(SandboxSettings())


router = APIRouter()


@router.post(
    "/run",
    summary="Run a command in a sandbox",
    description="Runs one bash command in one of the project's sandboxes and returns how it "
    "ended. Temporary, for testing sandbox access until agents have tools.",
    responses={
        200: {"description": "The command ran, or timed out; a failing command still answers 200."},
        409: {"description": "The project has no sandboxes yet."},
        502: {"description": "The sandbox refused or could not run the command."},
        503: {"description": "The sandbox can't be reached (e.g. still starting); retry later."},
        504: {"description": "The sandbox stopped answering before the command ended."},
    },
)
async def run_command(
    body: RunRequest, sandboxes: Annotated[Sandboxes, Depends(get_sandboxes)]
) -> RunResult:
    return await sandboxes.run(body.sandbox, body.command, body.timeout_seconds)
