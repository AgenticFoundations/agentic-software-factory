from dataclasses import dataclass, field
from typing import Any

from pydantic_ai.capabilities import AbstractCapability, WrapRunHandler
from pydantic_ai.run import AgentRunResult
from pydantic_ai.tools import RunContext
from pydantic_ai.workspaces import Workspace, WorkspaceBackend, WorkspaceRef

from asf_project_runtime.capabilities.project_repository import Branch, RepositoryWorkspace
from asf_project_runtime.repository.base import RepositoryStore
from asf_project_runtime.run_work import RunWork
from asf_project_runtime.sandboxes.base import SandboxRunner, SandboxWorkspace

type Built = tuple[SandboxWorkspace, RepositoryWorkspace]


@dataclass
class ProjectSandbox(AbstractCapability[RunWork]):
    """The project's sandbox, with the project's code checked out in it.

    What a run commits is saved after it, and each event the run emitted names the commit its work
    ended at.
    """

    sandboxes: SandboxRunner
    repository: RepositoryStore
    _built: dict[str | None, list[Built]] = field(default_factory=dict[str | None, list[Built]])

    def get_workspace(
        self, ctx: RunContext[RunWork], *, ref: WorkspaceRef | None
    ) -> WorkspaceBackend | None:
        # The ref is the sandbox the conversation last used. A run may ask more than once and use
        # one; building costs nothing, and each is closed with the run.
        sandbox = self.sandboxes.workspace(ref)
        if sandbox is None:
            return None
        workspace = RepositoryWorkspace(Workspace(sandbox), ctx.deps.event, self.repository)
        self._built.setdefault(ctx.run_id, []).append((sandbox, workspace))
        return workspace

    async def wrap_run(
        self, ctx: RunContext[RunWork], *, handler: WrapRunHandler
    ) -> AgentRunResult[Any]:
        try:
            result = await handler()
            built = self._built.get(ctx.run_id, [])
            used = next((w for _, w in built if w.branch is not None), None)
            if used is not None:
                commit = await used.save()
            else:
                commit = (await Branch.of(ctx.deps.event, self.repository)).start
            if commit is not None:
                ctx.deps.name_commit(commit)
            return result
        finally:
            for sandbox, _ in self._built.pop(ctx.run_id, []):
                await sandbox.aclose()
