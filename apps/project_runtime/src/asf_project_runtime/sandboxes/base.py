from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class RunResult:
    sandbox_id: str
    timed_out: bool
    exit_code: int | None
    stdout: str
    stderr: str


class SandboxError(Exception):
    """Base for the ways running a command in a sandbox can fail."""


class SandboxesNotSetUpError(SandboxError):
    """The runtime has no sandbox service configured."""

    def __init__(self) -> None:
        super().__init__("Sandboxes aren't set up for this runtime.")


class NoSandboxesReadyError(SandboxError):
    """The project has no sandboxes ready yet."""

    def __init__(self) -> None:
        super().__init__("The project has no sandboxes ready yet.")


class NoSandboxReadyError(SandboxError):
    """The sandbox the caller named is still starting."""

    def __init__(self) -> None:
        super().__init__("The sandbox isn't ready yet.")


class UnknownSandboxError(SandboxError):
    """The project has no sandbox with this id."""

    def __init__(self) -> None:
        super().__init__("The project has no sandbox with this id.")


class SandboxServiceUnreachableError(SandboxError):
    """The sandbox service can't be reached."""

    def __init__(self) -> None:
        super().__init__("The sandbox service can't be reached; retry later.")


class SandboxServiceRejectedError(SandboxError):
    """The sandbox service refused the request."""

    def __init__(self) -> None:
        super().__init__("The sandbox service rejected the request.")


class SandboxCommandFailedError(SandboxError):
    """The sandbox could not run the command."""

    def __init__(self) -> None:
        super().__init__("The sandbox could not run the command.")


class SandboxStoppedAnsweringError(SandboxError):
    """The sandbox stopped answering before the command ended."""

    def __init__(self) -> None:
        super().__init__("The sandbox stopped answering.")


@runtime_checkable
class Workspaces(Protocol):
    async def run(
        self, sandbox_id: str | None, command: str, timeout_seconds: int
    ) -> RunResult: ...
