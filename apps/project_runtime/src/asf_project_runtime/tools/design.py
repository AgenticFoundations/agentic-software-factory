from typing import Annotated

from pydantic import Field, JsonValue
from pydantic_ai import ModelRetry, RunContext

from asf_project_runtime.run_work import RunWork
from asf_project_runtime.tools.escalations import defer
from asf_project_runtime.tools.findings import Finding, checked_findings, checked_suggestions
from asf_project_runtime.workgraph.base import Emitted, WorkGraph
from asf_project_runtime.workgraph.event_types import (
    ARCHITECTURE_REVIEW_DUE,
    ARCHITECTURE_REVIEW_NO_CHANGE,
    DESIGN_APPROVED,
    DESIGN_CHANGES_REQUESTED,
    DESIGN_DRAFTED,
    DESIGN_FINALIZED,
    DESIGN_REOPENED,
    ESCALATION_ANSWERED,
    REQUIREMENTS_FINALIZED,
)

# A design review that keeps finding something never ends on its own.
MAX_DESIGN_ROUNDS = 3
DESIGN_ROUNDS_USED_UP = (
    "The design review sent this design back {rounds} times, so it goes to review no more: write "
    "the findings still open into the design as known risks, commit it, and end the run with "
    "`finalize_design`"
)
# Not offered on an answer, where asking again would go round in a loop.
OR_ASK = (
    "; or, if fixing one of them would break a requirement, ask the product manager with "
    "`raise_escalation`."
)
NOT_TO_REOPEN = (
    "Reopen the design only on an escalation it must change for, or on an architecture review; "
    "end this run as your instructions say for its event."
)
NOT_ON_REVIEW = (
    "Your run isn't on an architecture review; end it as your instructions say for its event."
)


class DesignTools:
    def __init__(self, graph: WorkGraph) -> None:
        self._graph = graph

    async def submit_design(
        self,
        ctx: RunContext[RunWork],
        document: Annotated[str, Field(description="The design's path in the workspace.")],
        response: Annotated[
            str | None,
            Field(description="After a review, what you did about each of its points."),
        ] = None,
    ) -> str:
        """Hands your new or changed design to the design review and ends your run.

        Commit it first.
        """
        work, event = ctx.deps.work, ctx.deps.event
        if work is not None and work.type == DESIGN_CHANGES_REQUESTED:
            rounds = await self._send_backs_since_finalized()
            if rounds >= MAX_DESIGN_ROUNDS:
                answered = event is not None and event.type == ESCALATION_ANSWERED
                refusal = DESIGN_ROUNDS_USED_UP.format(rounds=rounds)
                raise ModelRetry(refusal + ("." if answered else OR_ASK))
        payload: dict[str, JsonValue] = {"document": document, "response": response}
        return ctx.deps.hand_on(Emitted(DESIGN_DRAFTED, payload=payload))

    async def _send_backs_since_finalized(self) -> int:
        """Counted from the design or the requirements last finalized, whichever came later."""
        starts = [DESIGN_FINALIZED, REQUIREMENTS_FINALIZED]
        events = await self._graph.find(types=[DESIGN_CHANGES_REQUESTED, *starts])
        last = max((e.id for e in events if e.type in starts), default=0)
        return sum(e.type == DESIGN_CHANGES_REQUESTED and e.id > last for e in events)


async def reopen_design(
    ctx: RunContext[RunWork],
    reason: Annotated[
        str,
        Field(
            description=(
                "What in the design must change, and why: your next run changes it from this, and "
                "the escalation's asker, if any, waits for it."
            )
        ),
    ],
) -> str:
    """Reopens the design to change it in your next run, and ends your run.

    On an escalation, it also tells the asker the design changes first.
    """
    reopened = Emitted(DESIGN_REOPENED, payload={"reason": reason})
    if ctx.deps.on_escalation:
        return defer(ctx, reopened, reason)
    work = ctx.deps.work
    if work is None or work.type != ARCHITECTURE_REVIEW_DUE:
        raise ModelRetry(NOT_TO_REOPEN)
    return ctx.deps.hand_on(reopened)


async def keep_design(
    ctx: RunContext[RunWork],
    summary: Annotated[
        str, Field(description="What the review checked, and why nothing needs to change.")
    ],
) -> str:
    """Ends the architecture review, and your run, with the design as it is."""
    work = ctx.deps.work
    if work is None or work.type != ARCHITECTURE_REVIEW_DUE:
        raise ModelRetry(NOT_ON_REVIEW)
    no_change = Emitted(ARCHITECTURE_REVIEW_NO_CHANGE, payload={"summary": summary})
    return ctx.deps.hand_on(no_change)


async def finalize_design(
    ctx: RunContext[RunWork],
    document: Annotated[str, Field(description="The design's path in the workspace.")],
) -> str:
    """Hands the design as it stands to the manager to plan from and ends your run.

    Commit it first.
    """
    payload: dict[str, JsonValue] = {"document": document}
    return ctx.deps.hand_on(Emitted(DESIGN_FINALIZED, payload=payload))


async def approve_design(
    ctx: RunContext[RunWork],
    suggestions: Annotated[
        list[Finding],
        Field(
            default_factory=list[Finding],
            description="The low or nit findings, if any, for the architect to take or leave.",
        ),
    ],
) -> str:
    """Approves the design under review and ends your run."""
    payload: dict[str, JsonValue] = {
        "suggestions": checked_suggestions(suggestions, send_back="request_design_changes")
    }
    return ctx.deps.hand_on(Emitted(DESIGN_APPROVED, payload=payload))


async def request_design_changes(
    ctx: RunContext[RunWork],
    findings: Annotated[list[Finding], Field(description="Every finding, most severe first.")],
) -> str:
    """Sends the design back to the architect with what must change, and ends your run."""
    payload: dict[str, JsonValue] = {
        "findings": checked_findings(findings, approve="approve_design")
    }
    return ctx.deps.hand_on(Emitted(DESIGN_CHANGES_REQUESTED, payload=payload))
