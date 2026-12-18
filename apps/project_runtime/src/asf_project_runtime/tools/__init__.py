from typing import Any

from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai_harness.coder import Coder


def agent_tools() -> list[AbstractCapability[Any]]:
    # Repository instructions come with the work graph later, and nobody can answer the
    # agent's questions mid-run.
    return [
        Coder(
            repo_context=False,
            sub_agents=False,
            autonomy="max",
            instructions=(
                "Pass a timeout of at most 60 seconds to shell; run longer commands in the "
                "background and check their status file."
            ),
        )
    ]
