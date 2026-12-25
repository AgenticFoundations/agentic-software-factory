from dataclasses import dataclass, field
from typing import Any

import anyio
from pydantic_ai import CallToolsNode, DeferredToolRequests
from pydantic_ai.capabilities import AbstractCapability, AgentNode, NodeResult, WrapRunHandler
from pydantic_ai.messages import InstructionCapabilityPart, OperatorSource
from pydantic_ai.run import AgentRunResult
from pydantic_ai.tools import RunContext
from pydantic_ai.workspaces import WorkspaceBackend, WorkspaceRef
from pydantic_ai_harness.wrap_up_at_limits import wrapped_up_by
from pydantic_graph import End

from asf_project_runtime.capabilities.errors import SandboxLostError
from asf_project_runtime.capabilities.repository_workspace import Branch, RepositoryWorkspace
from asf_project_runtime.repository.base import RepositoryStore
from asf_project_runtime.run_work import MergeCheck, RunWork
from asf_project_runtime.sandboxes.base import SandboxRunner
from asf_project_runtime.sandboxes.errors import SandboxesNotSetUpError

WORKING_COPY = (
    "Your working copy of the project's code is checked out on a detached HEAD on purpose: commit "
    "there, and don't switch or create branches. It is removed when your run ends, also when you "
    "stop to ask the user a question, and only committed work is kept: commit before either. "
    "Main is `origin/main`: `git diff origin/main...HEAD` shows the work since."
)
COMMIT_FIRST = (
    "Your working copy has changes you haven't committed, and only commits are kept. Before you "
    "finish, even after recording your result, commit the files your work changed "
    "(`git add <paths>`, then `git commit -m ...`), list dependencies and build output in "
    "`.gitignore`, and remove anything else. If your job is to change no files, only remove them."
)


@dataclass(kw_only=True)
class CommitFirstPart(InstructionCapabilityPart, namespace="asf", name="commit_first"):
    pass


@dataclass
class ProjectSandbox(AbstractCapability[RunWork]):
    """The project's sandbox, with the project's code checked out in it.

    What a run commits is saved after it, and each event the run emitted names the commit its work
    ended at.
    """

    sandboxes: SandboxRunner
    repository: RepositoryStore
    # Read-only agents have no shell: they get no git instructions and nothing to commit.
    writes: bool = True
    _built: dict[str | None, list[RepositoryWorkspace]] = field(
        default_factory=dict[str | None, list[RepositoryWorkspace]]
    )
    _sent_back: set[str | None] = field(default_factory=set[str | None])

    def get_instructions(self) -> str | None:
        return WORKING_COPY if self.writes else None

    def get_workspace(
        self, ctx: RunContext[RunWork], *, ref: WorkspaceRef | None
    ) -> WorkspaceBackend | None:
        # The ref is the sandbox the conversation last used. A run may ask more than once and use
        # one; building costs nothing, and each is closed with the run.
        sandbox = self.sandboxes.workspace(ref)
        if sandbox is None:
            return None
        workspace = RepositoryWorkspace(sandbox, ctx.deps.event, self.repository)
        self._built.setdefault(ctx.run_id, []).append(workspace)
        return workspace

    async def after_node_run(
        self, ctx: RunContext[RunWork], *, node: AgentNode[RunWork], result: NodeResult[RunWork]
    ) -> NodeResult[RunWork]:
        # Sent back once only: a model that ends again has its reason, and its uncommitted work
        # goes with the working copy. A run paused to ask its caller, or wrapping up at its
        # limits, has no turn left; one merging into main must not commit.
        if (
            self.writes
            and isinstance(node, CallToolsNode)
            and isinstance(result, End)
            and not isinstance(result.data.output, DeferredToolRequests)
            and ctx.run_id not in self._sent_back
            and wrapped_up_by([m for m in ctx.messages if m.run_id == ctx.run_id]) is None
            and ctx.deps.to_merge is None
            and (used := self._checked_out(ctx)) is not None
            and await used.has_uncommitted_work()
        ):
            self._sent_back.add(ctx.run_id)
            ctx.enqueue(
                CommitFirstPart(content=COMMIT_FIRST, source=OperatorSource()),
                priority="when_idle",
            )
        return result

    async def wrap_run(
        self, ctx: RunContext[RunWork], *, handler: WrapRunHandler
    ) -> AgentRunResult[Any]:
        ctx.deps.check_merge = lambda approved: self._check_merge(ctx, approved)
        try:
            result = await handler()
            if (check_outcome := ctx.deps.check_outcome) is not None:
                # Agents are told to stop when a tool can't reach the sandbox, so a run that ends
                # without a result while its sandbox no longer answers failed for the sandbox.
                used = self._checked_out(ctx) or next(iter(self._built.get(ctx.run_id, [])), None)
                if not ctx.deps.emitted and used is not None and not await used.answers():
                    raise SandboxLostError
                await check_outcome(ctx.deps.emitted)
            used = self._checked_out(ctx)
            if ctx.deps.to_merge is not None:
                commit = await self._workspace(ctx).save_merge(ctx.deps.to_merge)
            elif used is not None:
                commit = await used.save()
            else:
                commit = (await Branch.for_run(ctx.deps.event, self.repository)).start
            if commit is not None:
                ctx.deps.stamp_commit(commit)
            return result
        finally:
            self._sent_back.discard(ctx.run_id)
            # Shielded: a cancelled run, such as a chat whose client left, still removes its
            # working copy.
            with anyio.CancelScope(shield=True):
                for workspace in self._built.pop(ctx.run_id, []):
                    await workspace.aclose()

    async def _check_merge(self, ctx: RunContext[RunWork], approved: str) -> MergeCheck:
        return await self._workspace(ctx).check_merge(approved)

    def _workspace(self, ctx: RunContext[RunWork]) -> RepositoryWorkspace:
        workspace = self._checked_out(ctx) or next(iter(self._built.get(ctx.run_id, [])), None)
        if workspace is None:
            raise SandboxesNotSetUpError
        return workspace

    def _checked_out(self, ctx: RunContext[RunWork]) -> RepositoryWorkspace | None:
        built = self._built.get(ctx.run_id, [])
        return next((w for w in built if w.checked_out is not None), None)
