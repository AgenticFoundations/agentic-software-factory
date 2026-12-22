from typing import Any, ClassVar

from pydantic_ai.capabilities import CombinedCapability
from pydantic_ai_harness.coder import FILE_TOOL_NAMES, Coder

from asf_project_runtime.capabilities.project_sandbox import ProjectSandbox
from asf_project_runtime.sandboxes.base import SandboxRunner


class CodeWriteCapability(CombinedCapability[Any]):
    TOOL_NAMES: ClassVar[tuple[str, ...]] = (*FILE_TOOL_NAMES, "shell")

    def __init__(self, sandboxes: SandboxRunner) -> None:
        super().__init__(
            [
                ProjectSandbox(sandboxes),
                # No repository to read instructions from, sub-runs would share the turn's
                # budget, and coding agents work unattended. Images are sent as they are:
                # shrinking them would decode files from the sandbox in this process.
                Coder(repo_context=False, sub_agents=False, autonomy="max", max_image_side=None),
            ]
        )
