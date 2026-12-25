from typing import Literal

from pydantic import BaseModel, Field, JsonValue
from pydantic_ai import ModelRetry

# A finding above low sends the work back; low ones are suggestions its author may take.
BLOCKING = {"critical", "high", "medium"}
BLOCKED = "A finding above low blocks it: send it back with `{tool}`."
NOT_BLOCKED = "No finding above low: approve it with `{tool}`, with any low ones as suggestions."


class Finding(BaseModel):
    severity: Literal["critical", "high", "medium", "low"] = Field(
        description="Critical, high or medium send the work back; low is a suggestion."
    )
    where: str = Field(description="The file and section.")
    problem: str = Field(description="What is wrong, and what it breaks.")
    fix: str = Field(description="The change that resolves it.")


def checked_suggestions(suggestions: list[Finding], *, send_back: str) -> list[JsonValue]:
    if any(s.severity in BLOCKING for s in suggestions):
        raise ModelRetry(BLOCKED.format(tool=send_back))
    return [s.model_dump() for s in suggestions]


def checked_findings(findings: list[Finding], *, approve: str) -> list[JsonValue]:
    if not any(f.severity in BLOCKING for f in findings):
        raise ModelRetry(NOT_BLOCKED.format(tool=approve))
    return [f.model_dump() for f in findings]
