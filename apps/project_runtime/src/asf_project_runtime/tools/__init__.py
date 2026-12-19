from collections.abc import Collection
from typing import Any

from asf_contracts.tools import ToolName
from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability, PrepareTools
from pydantic_ai.tools import ToolDefinition
from pydantic_ai_harness.coder import Coder

# The shell's own default wait, 270 seconds, outlasts the run.
SHELL_WAIT_SECONDS = 60
# Above the told wait, so only a call that ignores it is cut.
TOOL_SECONDS = SHELL_WAIT_SECONDS + 30


def agent_tools(names: Collection[ToolName]) -> list[AbstractCapability[Any]]:
    # An agent without tools gets none of the coding instructions either.
    if not names:
        return []

    async def listed(_ctx: RunContext[Any], tools: list[ToolDefinition]) -> list[ToolDefinition]:
        return [tool for tool in tools if tool.name in names]

    # No one answers mid-run, sub-runs would share its short budget, and there is no repository.
    return [
        Coder(
            repo_context=False,
            sub_agents=False,
            autonomy="max",
            instructions=(
                f"Pass a timeout of at most {SHELL_WAIT_SECONDS} seconds to shell; run longer "
                "commands in the background and check their status file."
            ),
        ),
        PrepareTools(listed),
    ]
