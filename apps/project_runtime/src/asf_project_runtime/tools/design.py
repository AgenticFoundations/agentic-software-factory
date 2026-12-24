from typing import Annotated, Literal

from pydantic import BaseModel, Field, JsonValue
from pydantic_ai import RunContext

from asf_project_runtime.tools.outbox import Outbox
from asf_project_runtime.workgraph.base import Emitted
from asf_project_runtime.workgraph.event_types import (
    DESIGN_APPROVED,
    DESIGN_CHANGES_REQUESTED,
    DESIGN_DRAFTED,
    DESIGN_FINALIZED,
)

DONE = "Recorded; end your run now."


class Finding(BaseModel):
    severity: Literal["critical", "high", "medium", "low"]
    where: str = Field(description="The file and section.")
    problem: str
    fix: str = Field(description="How to fix it.")


async def submit_design(
    ctx: RunContext[Outbox],
    document: Annotated[str, Field(description="The design's path in the workspace.")],
    commit: Annotated[str, Field(description="The commit that holds it.")],
    response: Annotated[
        str | None, Field(description="After a review, what you did about each of its points.")
    ] = None,
) -> str:
    """Hand a new or changed design to the design review, and end your run."""
    payload: dict[str, JsonValue] = {"document": document, "commit": commit, "response": response}
    ctx.deps.emitted.append(Emitted(DESIGN_DRAFTED, payload=payload))
    return DONE


async def finalize_design(
    ctx: RunContext[Outbox],
    document: Annotated[str, Field(description="The design's path in the workspace.")],
    commit: Annotated[str, Field(description="The commit that holds it.")],
) -> str:
    """Hand the approved design to the manager, who plans the work from it, and end your run."""
    payload: dict[str, JsonValue] = {"document": document, "commit": commit}
    ctx.deps.emitted.append(Emitted(DESIGN_FINALIZED, payload=payload))
    return DONE


async def approve_design(
    ctx: RunContext[Outbox],
    suggestions: Annotated[
        list[Finding], Field(description="The low findings, for the architect to take or leave.")
    ],
) -> str:
    """Approve the design under review, and end your run."""
    payload: dict[str, JsonValue] = {"suggestions": [s.model_dump() for s in suggestions]}
    ctx.deps.emitted.append(Emitted(DESIGN_APPROVED, payload=payload))
    return DONE


async def request_design_changes(
    ctx: RunContext[Outbox],
    findings: Annotated[list[Finding], Field(description="Every finding, most severe first.")],
) -> str:
    """Send the design back to the architect with what must change, and end your run."""
    payload: dict[str, JsonValue] = {"findings": [f.model_dump() for f in findings]}
    ctx.deps.emitted.append(Emitted(DESIGN_CHANGES_REQUESTED, payload=payload))
    return DONE
