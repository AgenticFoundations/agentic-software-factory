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


class SandboxRunner(Protocol):
    async def run(
        self, sandbox_id: str | None, command: str, timeout_seconds: int
    ) -> RunResult: ...
