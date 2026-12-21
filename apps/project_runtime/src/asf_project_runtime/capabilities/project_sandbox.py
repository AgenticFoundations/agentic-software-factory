from dataclasses import dataclass, field
from typing import Any

from pydantic_ai.capabilities import AbstractCapability, WrapRunHandler
from pydantic_ai.run import AgentRunResult
from pydantic_ai.tools import RunContext
from pydantic_ai.workspaces import WorkspaceBackend, WorkspaceRef

from asf_project_runtime.sandboxes.base import SandboxRunner, SandboxWorkspace


@dataclass
class ProjectSandbox(AbstractCapability[Any]):
    sandboxes: SandboxRunner
    _built: dict[str | None, list[SandboxWorkspace]] = field(
        default_factory=dict[str | None, list[SandboxWorkspace]]
    )

    def get_workspace(
        self, ctx: RunContext[Any], *, ref: WorkspaceRef | None
    ) -> WorkspaceBackend | None:
        # The ref is the sandbox the conversation last used. A run may ask more than once and use
        # one; building costs nothing, and each is closed with the run.
        workspace = self.sandboxes.workspace(ref)
        if workspace is not None:
            self._built.setdefault(ctx.run_id, []).append(workspace)
        return workspace

    async def wrap_run(
        self, ctx: RunContext[Any], *, handler: WrapRunHandler
    ) -> AgentRunResult[Any]:
        try:
            return await handler()
        finally:
            for workspace in self._built.pop(ctx.run_id, []):
                await workspace.aclose()
