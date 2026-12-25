from typing import Annotated

from pydantic import Field, JsonValue
from pydantic_ai import ModelRetry, RunContext

from asf_project_runtime.run_work import RunWork, Work
from asf_project_runtime.workgraph.base import Emitted
from asf_project_runtime.workgraph.event_types import (
    ESCALATION_ANSWERED,
    ESCALATION_DEFERRED,
    ESCALATION_RAISED,
)

NOBODY = (
    "No one in the team is `{to}`; name a role's key, such as `architect` or `product-manager`."
)
NOT_ON_ESCALATION = "Your run isn't on an escalation; only a run on one replies to it."


async def raise_escalation(
    ctx: RunContext[RunWork],
    to: Annotated[
        str,
        Field(
            description="Who answers: a role's key, such as `product-manager`, or an agent's name."
        ),
    ],
    question: Annotated[
        str, Field(description="The question, with what you need to know and why.")
    ],
) -> str:
    """Asks another member of the team a question only they can answer, and ends your run.

    Your work goes on in a new run once they answer.
    """
    run_work, work = ctx.deps, ctx.deps.work
    if run_work.resolve is not None and run_work.resolve(to) is None:
        raise ModelRetry(NOBODY.format(to=to))
    payload: dict[str, JsonValue] = {"to": to, "question": question}
    task = None
    if work is not None:
        # The reply carries the work it was asked on, so its run can carry on with it.
        payload["asked_on"] = {
            "type": work.type,
            "payload": dict(work.payload),
            "id": work.event_id,
        }
        task = work.task
    return run_work.hand_on(Emitted(ESCALATION_RAISED, task=task, payload=payload))


async def answer_escalation(
    ctx: RunContext[RunWork],
    answer: Annotated[str, Field(description="Your answer, with its reason.")],
) -> str:
    """Answers the escalation your run is on, and ends your run."""
    escalation = _escalation(ctx)
    payload = _reply(escalation) | {"answer": answer}
    return ctx.deps.hand_on(Emitted(ESCALATION_ANSWERED, task=escalation.task, payload=payload))


def defer(ctx: RunContext[RunWork], reopened: Emitted) -> str:
    """Replies to the run's escalation that `reopened` must be done first, and ends the run."""
    escalation = _escalation(ctx)
    payload = _reply(escalation) | {"reason": reopened.payload.get("reason")}
    deferral = Emitted(ESCALATION_DEFERRED, task=escalation.task, payload=payload)
    return ctx.deps.hand_on(reopened, deferral=deferral)


def on_escalation(ctx: RunContext[RunWork]) -> bool:
    work = ctx.deps.work
    return work is not None and work.type == ESCALATION_RAISED


def _escalation(ctx: RunContext[RunWork]) -> Work:
    work = ctx.deps.work
    if work is None or work.type != ESCALATION_RAISED or work.event_id is None:
        raise ModelRetry(NOT_ON_ESCALATION)
    return work


def _reply(escalation: Work) -> dict[str, JsonValue]:
    return {"reply_to": escalation.event_id, "asked_on": escalation.payload.get("asked_on")}
