from typing import Any

from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai_harness.coder import Coder


def agent_tools() -> list[AbstractCapability[Any]]:
    # No repo instructions yet, no second agent to delegate to, and nobody can answer
    # questions mid-run.
    return [Coder(repo_context=False, sub_agents=False, autonomy="max")]
