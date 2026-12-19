from typing import Any

from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai_harness.coder import Coder

# What the agent is told to give a shell call: the shell's own default wait, 270 seconds, is
# longer than the whole run.
SHELL_WAIT_SECONDS = 60
# Cuts a tool call that ignores the told wait, with room above it for the result to come back.
TOOL_SECONDS = SHELL_WAIT_SECONDS + 30


def agent_tools() -> list[AbstractCapability[Any]]:
    # Nobody can answer the agent's questions mid-run, a delegated sub-run would share the run's
    # one short time budget, and the sandbox holds no repository whose instructions to follow.
    return [
        Coder(
            repo_context=False,
            sub_agents=False,
            autonomy="max",
            instructions=(
                f"Pass a timeout of at most {SHELL_WAIT_SECONDS} seconds to shell; run longer "
                "commands in the background and check their status file."
            ),
        )
    ]
