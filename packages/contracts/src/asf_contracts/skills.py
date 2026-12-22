from typing import Literal

# Must match the skill folders the runtime ships.
SkillName = Literal[
    "verify-change",
    "write-requirements",
    "elicit-requirements",
    "validate-requirements",
    "manage-requirement-changes",
    "sdoc-requirements",
]
