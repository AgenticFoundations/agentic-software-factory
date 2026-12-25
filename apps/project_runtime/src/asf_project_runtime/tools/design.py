from typing import Annotated, Literal

from pydantic import BaseModel, Field, JsonValue
from pydantic_ai import ModelRetry, RunContext

from asf_project_runtime.tools.run_work import RunWork
from asf_project_runtime.workgraph.base import Emitted
from asf_project_runtime.workgraph.event_types import (
    DESIGN_APPROVED,
    DESIGN_CHANGES_REQUESTED,
    DESIGN_DRAFTED,
    DESIGN_FINALIZED,
)

# A finding above low sends the design back; low ones are suggestions the architect may take.
BLOCKING = {"critical", "high", "medium"}
BLOCKED = "A finding above low blocks the design: send it with request_design_changes."
NOT_BLOCKED = "No finding above low: approve the design, with any low ones as suggestions."


class Finding(BaseModel):
    severity: Literal["critical", "high", "medium", "low"] = Field(
        description="Critical, high or medium send the design back; low is a suggestion."
    )
    where: str = Field(description="The file and section.")
    problem: str = Field(description="What is wrong, and what it breaks.")
    fix: str = Field(description="The change that resolves it.")


async def submit_design(
    ctx: RunContext[RunWork],
    document: Annotated[str, Field(description="The design's path in the workspace.")],
    commit: Annotated[str, Field(description="The commit that holds it.")],
    response: Annotated[
        str | None, Field(description="After a review, what you did about each of its points.")
    ] = None,
) -> str:
    """Hand a new or changed design to the design review, and end your run."""
    payload: dict[str, JsonValue] = {"document": document, "commit": commit, "response": response}
    return ctx.deps.hand_on(Emitted(DESIGN_DRAFTED, payload=payload))


async def finalize_design(
    ctx: RunContext[RunWork],
    document: Annotated[str, Field(description="The design's path in the workspace.")],
    commit: Annotated[str, Field(description="The commit that holds it.")],
) -> str:
    """Hand the approved design to the manager, who plans the work from it, and end your run."""
    payload: dict[str, JsonValue] = {"document": document, "commit": commit}
    return ctx.deps.hand_on(Emitted(DESIGN_FINALIZED, payload=payload))


async def approve_design(
    ctx: RunContext[RunWork],
    suggestions: Annotated[
        list[Finding],
        Field(
            default_factory=list[Finding],
            description="The low findings, if any, for the architect to take or leave.",
        ),
    ],
) -> str:
    """Approve the design under review, and end your run."""
    if any(s.severity in BLOCKING for s in suggestions):
        raise ModelRetry(BLOCKED)
    payload: dict[str, JsonValue] = {"suggestions": [s.model_dump() for s in suggestions]}
    return ctx.deps.hand_on(Emitted(DESIGN_APPROVED, payload=payload))


async def request_design_changes(
    ctx: RunContext[RunWork],
    findings: Annotated[list[Finding], Field(description="Every finding, most severe first.")],
) -> str:
    """Send the design back to the architect with what must change, and end your run."""
    if not any(f.severity in BLOCKING for f in findings):
        raise ModelRetry(NOT_BLOCKED)
    payload: dict[str, JsonValue] = {"findings": [f.model_dump() for f in findings]}
    return ctx.deps.hand_on(Emitted(DESIGN_CHANGES_REQUESTED, payload=payload))
