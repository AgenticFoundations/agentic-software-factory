from typing import Literal

# Must match the skill folders the runtime ships.
SkillName = Literal[
    "verify-change",
    "debug-failure",
    "respond-to-review",
    "write-design",
    "review-design",
    "review-change",
    "review-architecture",
    "plan-tasks",
    "verify-acceptance",
    "write-requirements",
    "elicit-requirements",
    "validate-requirements",
    "manage-requirement-changes",
    "sdoc-requirements",
]
