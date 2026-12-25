from typing import Annotated

from pydantic import Field, JsonValue
from pydantic_ai import RunContext

from asf_project_runtime.run_work import RunWork
from asf_project_runtime.tools.findings import Finding, blocking, suggestions_only
from asf_project_runtime.workgraph.base import Emitted
from asf_project_runtime.workgraph.event_types import (
    DESIGN_APPROVED,
    DESIGN_CHANGES_REQUESTED,
    DESIGN_DRAFTED,
    DESIGN_FINALIZED,
)


async def submit_design(
    ctx: RunContext[RunWork],
    document: Annotated[str, Field(description="The design's path in the workspace.")],
    response: Annotated[
        str | None, Field(description="After a review, what you did about each of its points.")
    ] = None,
) -> str:
    """Hands your new or changed design to the design review and ends your run. Commit it first."""
    payload: dict[str, JsonValue] = {"document": document, "response": response}
    return ctx.deps.hand_on(Emitted(DESIGN_DRAFTED, payload=payload))


async def finalize_design(
    ctx: RunContext[RunWork],
    document: Annotated[str, Field(description="The design's path in the workspace.")],
) -> str:
    """Hands the approved design to the manager to plan from and ends your run. Commit it first."""
    payload: dict[str, JsonValue] = {"document": document}
    return ctx.deps.hand_on(Emitted(DESIGN_FINALIZED, payload=payload))


async def approve_design(
    ctx: RunContext[RunWork],
    suggestions: Annotated[
        list[Finding], Field(description="The low findings, for the architect to take or leave.")
    ],
) -> str:
    """Approve the design under review, and end your run."""
    payload: dict[str, JsonValue] = {
        "suggestions": suggestions_only(suggestions, send_back="request_design_changes")
    }
    return ctx.deps.hand_on(Emitted(DESIGN_APPROVED, payload=payload))


async def request_design_changes(
    ctx: RunContext[RunWork],
    findings: Annotated[list[Finding], Field(description="Every finding, most severe first.")],
) -> str:
    """Send the design back to the architect with what must change, and end your run."""
    payload: dict[str, JsonValue] = {"findings": blocking(findings, approve="approve_design")}
    return ctx.deps.hand_on(Emitted(DESIGN_CHANGES_REQUESTED, payload=payload))
