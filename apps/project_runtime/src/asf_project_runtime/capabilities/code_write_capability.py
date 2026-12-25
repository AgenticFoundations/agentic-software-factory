from typing import Any, ClassVar

from pydantic_ai.capabilities import CombinedCapability
from pydantic_ai_harness.coder import FILE_TOOL_NAMES, Coder
from pydantic_ai_harness.require_verification import RequireVerification
from pydantic_ai_harness.work_log import WorkLog, WorkLogStore

from asf_project_runtime.capabilities.project_sandbox import ProjectSandbox
from asf_project_runtime.repository.base import RepositoryStore
from asf_project_runtime.sandboxes.base import SandboxRunner


class CodeWriteCapability(CombinedCapability[Any]):
    TOOL_NAMES: ClassVar[tuple[str, ...]] = (
        *FILE_TOOL_NAMES,
        "shell",
        "search_work_log",
        "read_work_log",
    )

    def __init__(
        self,
        sandboxes: SandboxRunner,
        repository: RepositoryStore,
        work_logs: WorkLogStore,
        *,
        attended: bool,
    ) -> None:
        super().__init__(
            [
                ProjectSandbox(sandboxes, repository),
                # Reading the repository's instructions would wait for the sandbox at the start of
                # every turn, and a chat must go on while it starts. Sub-runs would share the
                # turn's budget. An agent the user chats with asks when a choice is really theirs;
                # any other is told nobody will answer. Images are sent as they are: shrinking
                # them would decode files from the sandbox in this process.
                Coder(
                    repo_context=not attended,
                    sub_agents=False,
                    autonomy="high" if attended else "max",
                    max_image_side=None,
                ),
                # Documents need no passing check: anything under docs/, and markup anywhere
                # (`.sdoc` is StrictDoc).
                RequireVerification(exempt_paths=("docs/*", "*.md", "*.mdx", "*.rst", "*.sdoc")),
                WorkLog(work_logs),
            ]
        )
