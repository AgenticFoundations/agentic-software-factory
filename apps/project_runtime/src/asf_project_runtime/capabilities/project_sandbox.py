from dataclasses import dataclass, field
from typing import Any

import anyio
from pydantic_ai import CallToolsNode, DeferredToolRequests
from pydantic_ai.capabilities import AbstractCapability, AgentNode, NodeResult, WrapRunHandler
from pydantic_ai.messages import InstructionCapabilityPart, ModelResponse, OperatorSource
from pydantic_ai.run import AgentRunResult
from pydantic_ai.tools import RunContext
from pydantic_ai.workspaces import WorkspaceBackend, WorkspaceRef
from pydantic_ai_harness.wrap_up_at_limits import WrapUpPart
from pydantic_graph import End

from asf_project_runtime.capabilities.repository_workspace import Branch, RepositoryWorkspace
from asf_project_runtime.repository.base import RepositoryStore
from asf_project_runtime.run_work import RunWork
from asf_project_runtime.sandboxes.base import SandboxRunner

COMMIT_FIRST = (
    "Your working copy has changes you haven't committed, and only commits are kept. Before you "
    "finish, even after recording your result, commit what belongs to your work "
    "(`git add -A && git commit -m ...`) and remove what doesn't."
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
    _built: dict[str | None, list[RepositoryWorkspace]] = field(
        default_factory=dict[str | None, list[RepositoryWorkspace]]
    )
    _sent_back: set[str | None] = field(default_factory=set[str | None])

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
        # Sent back once: a model that ends again has its reason, and what it left goes with the
        # working copy. A run paused for its caller, or one past its limits, can't take a turn.
        if (
            isinstance(node, CallToolsNode)
            and isinstance(result, End)
            and not isinstance(result.data.output, DeferredToolRequests)
            and ctx.run_id not in self._sent_back
            and not _wrapped_up(ctx)
            and (used := self._used(ctx)) is not None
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
        try:
            result = await handler()
            used = self._used(ctx)
            if used is not None:
                commit = await used.save()
            else:
                commit = (await Branch.for_run(ctx.deps.event, self.repository)).start
            if commit is not None:
                ctx.deps.stamp_commit(commit)
            return result
        finally:
            self._sent_back.discard(ctx.run_id)
            # A run cancelled, as a chat whose client left, still leaves its sandbox tidy.
            with anyio.CancelScope(shield=True):
                for workspace in self._built.pop(ctx.run_id, []):
                    await workspace.aclose()

    def _used(self, ctx: RunContext[RunWork]) -> RepositoryWorkspace | None:
        built = self._built.get(ctx.run_id, [])
        return next((w for w in built if w.checked_out is not None), None)


def _wrapped_up(ctx: RunContext[RunWork]) -> bool:
    # What came in since the response before the last one: each queued part is its own request.
    responses = [i for i, m in enumerate(ctx.messages) if isinstance(m, ModelResponse)]
    start = responses[-2] + 1 if len(responses) >= 2 else 0
    end = responses[-1] if responses else 0
    return any(isinstance(p, WrapUpPart) for m in ctx.messages[start:end] for p in m.parts)
