from typing import Literal

# Must match the skill folders the runtime ships.
SkillName = Literal[
    "verify-change",
    "elicit-requirements",
    "write-requirements",
    "validate-requirements",
    "manage-requirement-changes",
    "sdoc-requirements",
]
VERIFY_CHANGE: SkillName = "verify-change"
