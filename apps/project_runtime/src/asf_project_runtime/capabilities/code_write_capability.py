from typing import Any, ClassVar

from pydantic_ai.capabilities import CombinedCapability
from pydantic_ai_harness.coder import FILE_TOOL_NAMES, Coder

from asf_project_runtime.capabilities.project_sandbox import ProjectSandbox
from asf_project_runtime.sandboxes.base import SandboxRunner

# The shell's own default wait, 270 seconds, outlasts the run.
SHELL_WAIT_SECONDS = 60


class CodeWriteCapability(CombinedCapability[Any]):
    TOOL_NAMES: ClassVar[tuple[str, ...]] = (*FILE_TOOL_NAMES, "shell")

    def __init__(self, sandboxes: SandboxRunner) -> None:
        super().__init__(
            [
                ProjectSandbox(sandboxes),
                # There is no repository to read instructions from, and sub-runs would share the
                # turn's short budget. Only the user-facing agent talks to the user, so a coding
                # agent never waits for an answer.
                Coder(
                    repo_context=False,
                    sub_agents=False,
                    autonomy="max",
                    instructions=(
                        f"Pass a timeout of at most {SHELL_WAIT_SECONDS} seconds to shell; run "
                        "longer commands in the background and check their status file."
                    ),
                ),
            ]
        )
