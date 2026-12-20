from collections.abc import Collection
from dataclasses import dataclass, field
from typing import Any

from asf_contracts.tools import CODING_TOOL_NAMES, ToolName
from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability, PrepareTools, WrapRunHandler
from pydantic_ai.run import AgentRunResult
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.workspaces import WorkspaceBackend, WorkspaceRef
from pydantic_ai_harness.ask_user import AskUser
from pydantic_ai_harness.coder import Coder

from asf_project_runtime.sandboxes.base import SandboxRunner, SandboxWorkspace

ASK_USER: ToolName = "ask_user_question"
# The shell's own default wait, 270 seconds, outlasts the run.
SHELL_WAIT_SECONDS = 60
# Above the told wait, so only a call that ignores it is cut.
TOOL_SECONDS = SHELL_WAIT_SECONDS + 30


@dataclass(frozen=True)
class ToolRegistry:
    sandboxes: SandboxRunner

    def capabilities(self, names: Collection[ToolName]) -> list[AbstractCapability[Any]]:
        asks = ASK_USER in names
        # No answerer: the user's client answers, in the next turn.
        tools: list[AbstractCapability[Any]] = [AskUser(answerer=None)] if asks else []
        # Coder adds its instructions even when every tool is filtered out, so it's left out
        # entirely.
        if not any(name in CODING_TOOL_NAMES for name in names):
            return tools

        async def listed(
            _ctx: RunContext[Any], tools: list[ToolDefinition]
        ) -> list[ToolDefinition]:
            return [tool for tool in tools if tool.name in names]

        # Sub-runs would share the turn's short budget, and there is no repository. An agent that
        # can't ask the user is told that no one answers.
        return [
            *tools,
            Coder(
                repo_context=False,
                sub_agents=False,
                autonomy="high" if asks else "max",
                instructions=(
                    f"Pass a timeout of at most {SHELL_WAIT_SECONDS} seconds to shell; run longer "
                    "commands in the background and check their status file."
                ),
            ),
            PrepareTools(listed),
            ProjectSandbox(self.sandboxes),
        ]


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
