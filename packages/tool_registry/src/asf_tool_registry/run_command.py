"""Tool: run a shell command."""

from typing import Literal

from pydantic import BaseModel, Field

from asf_tool_registry.common import MAX_OUTPUT_BYTES, MAX_TIMEOUT_SECONDS, RelativePath


class RunCommandRequest(BaseModel):
    """Run a shell command inside the sandbox workspace."""

    op: Literal["run"] = Field(
        default="run", description="Action type (set automatically).", examples=["run"]
    )
    command: str = Field(
        min_length=1,
        max_length=10_000,
        description="Shell command, run with `bash -c`.",
        examples=["pytest -q"],
    )
    cwd: RelativePath = "."
    timeout_seconds: float = Field(
        default=120,
        gt=0,
        le=MAX_TIMEOUT_SECONDS,
        description="Kill the command (and everything it started) after this many seconds.",
        examples=[120],
    )
    max_output_bytes: int = Field(
        default=32_000,
        gt=0,
        le=MAX_OUTPUT_BYTES,
        description="Keep at most this many bytes of stdout and of stderr (head and tail).",
        examples=[32_000],
    )


class RunCommandResult(BaseModel):
    """Outcome of a command."""

    exit_code: int = Field(
        description="Process exit code. Negative means killed by that signal.", examples=[0]
    )
    timed_out: bool = Field(description="True if the command hit its timeout.", examples=[False])
    stdout: str = Field(description="Standard output (possibly truncated).", examples=["3 passed"])
    stderr: str = Field(description="Standard error (possibly truncated).", examples=[""])
    truncated: bool = Field(
        description="True if stdout or stderr was cut to `max_output_bytes`.", examples=[False]
    )
    duration_seconds: float = Field(description="Wall-clock run time.", examples=[1.42])
