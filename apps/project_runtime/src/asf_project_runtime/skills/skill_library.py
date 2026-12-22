from collections.abc import Collection
from pathlib import Path
from typing import Any

from asf_contracts.skills import SkillName
from pydantic_ai.workspaces import LocalWorkspaceBackend
from pydantic_ai_harness.skills import Skills

# One folder per skill. Read from the runtime's own files, never the sandbox, so what an agent
# loads is what this harness ships, and the project's code can't add or change a skill.
DEFINITIONS_DIR = Path(__file__).parent / "definitions"


def agent_skills(names: Collection[SkillName]) -> Skills[Any]:
    return Skills(".", include=names, workspace=LocalWorkspaceBackend(DEFINITIONS_DIR))
