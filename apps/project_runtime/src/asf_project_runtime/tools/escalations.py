from typing import Annotated

from pydantic import Field, JsonValue
from pydantic_ai import ModelRetry, RunContext

from asf_project_runtime.tools.run_work import RunWork
from asf_project_runtime.workgraph.base import Emitted
from asf_project_runtime.workgraph.event_types import ESCALATION_ANSWERED, ESCALATION_RAISED

NOBODY = (
    "No one in the team is `{to}`; name a role's key, such as `architect` or `product-manager`."
)
NOT_ON_ESCALATION = "Your run isn't on an escalation; only a run on one answers it."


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
    """Ask another member of the team a question only they can answer, and end your run.

    Your work goes on in a new run once they answer.
    """
    run_work, event = ctx.deps, ctx.deps.event
    if run_work.resolve is not None and run_work.resolve(to) is None:
        raise ModelRetry(NOBODY.format(to=to))
    payload: dict[str, JsonValue] = {"to": to, "question": question}
    task = None
    if event is not None:
        # The answer carries the work it was asked on, so its run can carry on with it; asked
        # again on an answer, it is still that same work.
        asked_on = {"type": event.type, "payload": dict(event.payload)}
        if event.type == ESCALATION_ANSWERED:
            asked_on = event.payload.get("asked_on")
        payload["asked_on"] = asked_on
        task = event.task
    return run_work.hand_on(Emitted(ESCALATION_RAISED, task=task, payload=payload))


async def answer_escalation(
    ctx: RunContext[RunWork],
    answer: Annotated[str, Field(description="Your answer, with its reason.")],
) -> str:
    """Answer the escalation your run is on, and end your run."""
    escalation = ctx.deps.event
    if escalation is None or escalation.type != ESCALATION_RAISED:
        raise ModelRetry(NOT_ON_ESCALATION)
    payload: dict[str, JsonValue] = {
        "reply_to": escalation.id,
        "answer": answer,
        "asked_on": escalation.payload.get("asked_on"),
    }
    return ctx.deps.hand_on(Emitted(ESCALATION_ANSWERED, task=escalation.task, payload=payload))
