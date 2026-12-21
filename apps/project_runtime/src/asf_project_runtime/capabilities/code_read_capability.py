from typing import Any, ClassVar

from pydantic_ai.capabilities import CombinedCapability
from pydantic_ai_harness.file_system import FileSystem

from asf_project_runtime.capabilities.project_sandbox import ProjectSandbox
from asf_project_runtime.sandboxes.base import SandboxRunner


class CodeReadCapability(CombinedCapability[Any]):
    TOOL_NAMES: ClassVar[tuple[str, ...]] = ("read_file", "list_files", "grep")

    def __init__(self, sandboxes: SandboxRunner) -> None:
        super().__init__(
            [
                ProjectSandbox(sandboxes),
                # One writer per sandbox: hashes would only add tokens to every read.
                FileSystem(tools=self.TOOL_NAMES, content_hashes=False),
            ]
        )
