from dataclasses import dataclass
from typing import Protocol

MAX_OUTPUT = 64 * 1024


@dataclass(frozen=True)
class RunResult:
    sandbox_id: str
    timed_out: bool
    exit_code: int | None
    stdout: str
    stderr: str


class SandboxError(Exception):
    message = "A sandbox command failed."

    def __init__(self) -> None:
        super().__init__(self.message)


class SandboxesNotSetUpError(SandboxError):
    message = "Sandboxes aren't set up for this runtime."


class ProjectHasNoReadySandboxError(SandboxError):
    message = "The project has no sandboxes ready yet."


class SandboxNotReadyError(SandboxError):
    message = "The sandbox isn't ready yet."


class UnknownSandboxError(SandboxError):
    message = "The project has no sandbox with this id."


class SandboxServiceUnreachableError(SandboxError):
    message = "The sandbox service can't be reached; retry later."


class SandboxServiceRejectedError(SandboxError):
    message = "The sandbox service rejected the request."


class SandboxCommandFailedError(SandboxError):
    message = "The sandbox could not run the command."


class SandboxStoppedAnsweringError(SandboxError):
    message = "The sandbox stopped answering."


class SandboxRunner(Protocol):
    async def run(
        self, sandbox_id: str | None, command: str, timeout_seconds: int
    ) -> RunResult: ...
