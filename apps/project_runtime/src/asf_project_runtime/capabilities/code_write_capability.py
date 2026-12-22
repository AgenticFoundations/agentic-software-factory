from typing import Any, ClassVar

from pydantic_ai.capabilities import CombinedCapability
from pydantic_ai_harness.coder import FILE_TOOL_NAMES, Coder

from asf_project_runtime.capabilities.project_sandbox import ProjectSandbox
from asf_project_runtime.sandboxes.base import SandboxRunner


class CodeWriteCapability(CombinedCapability[Any]):
    TOOL_NAMES: ClassVar[tuple[str, ...]] = (*FILE_TOOL_NAMES, "shell")

    def __init__(self, sandboxes: SandboxRunner, *, attended: bool) -> None:
        super().__init__(
            [
                ProjectSandbox(sandboxes),
                # No repository to read instructions from, and sub-runs would share the turn's
                # budget. An agent the user chats with asks when a choice is really theirs; any
                # other is told nobody will answer. Images are sent as they are: shrinking them
                # would decode files from the sandbox in this process.
                Coder(
                    repo_context=False,
                    sub_agents=False,
                    autonomy="high" if attended else "max",
                    max_image_side=None,
                ),
            ]
        )
