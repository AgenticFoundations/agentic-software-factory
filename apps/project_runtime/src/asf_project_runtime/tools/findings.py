from typing import Literal

from pydantic import BaseModel, Field, JsonValue
from pydantic_ai import ModelRetry

# A finding above low sends the work back; low and nit ones are suggestions its author may take.
ABOVE_LOW = {"critical", "high", "medium"}
SENDS_BACK = "A finding above low sends the work back: use `{tool}`, with every finding."
APPROVES = "No finding above low: approve with `{tool}`, with any low or nit ones as suggestions."


class Finding(BaseModel):
    severity: Literal["critical", "high", "medium", "low", "nit"] = Field(
        description="Critical, high or medium send the work back; low and nit are suggestions."
    )
    where: str = Field(
        description="Where it is: the file and section or line, or the scenario that failed."
    )
    problem: str = Field(description="What is wrong, and what it breaks.")
    fix: str = Field(description="The change that resolves it.")
    requirement_ids: list[str] = Field(
        default_factory=list[str],
        description="The ids of the requirements it breaks, as the requirements write them.",
    )


def checked_suggestions(suggestions: list[Finding], *, send_back: str) -> list[JsonValue]:
    if any(s.severity in ABOVE_LOW for s in suggestions):
        raise ModelRetry(SENDS_BACK.format(tool=send_back))
    return [s.model_dump() for s in suggestions]


def checked_findings(findings: list[Finding], *, approve: str) -> list[JsonValue]:
    if not any(f.severity in ABOVE_LOW for f in findings):
        raise ModelRetry(APPROVES.format(tool=approve))
    return [f.model_dump() for f in findings]
