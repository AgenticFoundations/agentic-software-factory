"""Tool: run a shell command in its own process group, with a timeout."""

import os
import signal
import subprocess
import time
from pathlib import Path

from asf_tool_registry import RunCommandRequest, RunCommandResult

from asf_sandbox_runtime.workspace import ActionError, resolve


def truncate(data: bytes, limit: int) -> tuple[str, bool]:
    """Decode, keeping the head and tail when longer than `limit` bytes."""
    if len(data) <= limit:
        return data.decode(errors="replace"), False
    half = limit // 2
    cut = len(data) - 2 * half
    text = (
        data[:half].decode(errors="replace")
        + f"\n... [{cut} bytes truncated] ...\n"
        + data[-half:].decode(errors="replace")
    )
    return text, True


def kill_group(process: subprocess.Popen[bytes]) -> None:
    """SIGKILL the command's process group until it is gone (a fork bomb keeps spawning).

    The leader is reaped each round so a zombie doesn't keep the group alive. Bounded: ~1s.
    """
    for _ in range(100):
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):  # macOS: EPERM when only zombies remain
            return
        process.poll()
        time.sleep(0.01)


def run_command(root: Path, action: RunCommandRequest) -> RunCommandResult:
    cwd = resolve(root, action.cwd)
    if not cwd.is_dir():
        raise ActionError("not_a_directory", action.cwd)
    started = time.monotonic()
    # New session: on timeout we kill the whole process group, not just bash.
    with subprocess.Popen(
        ["/bin/bash", "-c", action.command],
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    ) as process:
        timed_out = False
        try:
            stdout, stderr = process.communicate(timeout=action.timeout_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            kill_group(process)
            stdout, stderr = process.communicate()
    out, out_cut = truncate(stdout, action.max_output_bytes)
    err, err_cut = truncate(stderr, action.max_output_bytes)
    return RunCommandResult(
        exit_code=process.returncode,
        timed_out=timed_out,
        stdout=out,
        stderr=err,
        truncated=out_cut or err_cut,
        duration_seconds=round(time.monotonic() - started, 3),
    )
