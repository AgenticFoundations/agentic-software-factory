from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Protocol

from pydantic_ai.workspaces import WorkspaceBackend

MAX_OUTPUT = 64 * 1024


@dataclass(frozen=True)
class RunResult:
    sandbox_id: str
    timed_out: bool
    exit_code: int | None
    stdout: str
    stderr: str


@dataclass(frozen=True)
class SandboxWorkspace:
    sandbox_id: str
    backend: WorkspaceBackend


class SandboxRunner(Protocol):
    async def run(
        self, sandbox_id: str | None, command: str, timeout_seconds: int
    ) -> RunResult: ...

    def workspace(
        self, sandbox_id: str | None
    ) -> AbstractAsyncContextManager[SandboxWorkspace]: ...
