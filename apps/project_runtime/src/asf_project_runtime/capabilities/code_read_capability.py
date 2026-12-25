from typing import Any, ClassVar

from pydantic_ai.capabilities import CombinedCapability
from pydantic_ai_harness.coder import FILE_TOOL_NAMES
from pydantic_ai_harness.detect_loops import DetectLoops
from pydantic_ai_harness.file_system import READ_ONLY_TOOL_NAMES, FileSystem
from pydantic_ai_harness.repair_tool_arguments import RepairToolArguments
from pydantic_ai_harness.repo_context import RepoContext
from pydantic_ai_harness.wrap_up_at_limits import WrapUpAtLimits

from asf_project_runtime.capabilities.project_sandbox import ProjectSandbox
from asf_project_runtime.repository.base import RepositoryStore
from asf_project_runtime.sandboxes.base import SandboxRunner


class CodeReadCapability(CombinedCapability[Any]):
    TOOL_NAMES: ClassVar[tuple[str, ...]] = tuple(
        name for name in FILE_TOOL_NAMES if name in READ_ONLY_TOOL_NAMES
    )

    def __init__(
        self, sandboxes: SandboxRunner, repository: RepositoryStore, *, attended: bool
    ) -> None:
        # The repository's instruction files are read when a run starts, which would wait for the
        # sandbox; a chat must go on while it starts.
        repo_context = [] if attended else [RepoContext[Any](walk_up="repo_root")]
        super().__init__(
            [
                ProjectSandbox(sandboxes, repository),
                # It never writes, so hashes would only add tokens to every read.
                FileSystem(tools=FILE_TOOL_NAMES, read_only=True, content_hashes=False),
                *repo_context,
                # The safeguards for long runs that writing gets with its coding capability.
                DetectLoops[Any](repeated_call_threshold=None),
                WrapUpAtLimits[Any](),
                RepairToolArguments[Any](),
            ]
        )
