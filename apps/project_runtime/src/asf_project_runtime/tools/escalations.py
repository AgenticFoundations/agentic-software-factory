from typing import Annotated

from pydantic import Field, JsonValue
from pydantic_ai import ModelRetry, RunContext

from asf_project_runtime.tools.outbox import Outbox
from asf_project_runtime.workgraph.base import Emitted
from asf_project_runtime.workgraph.event_types import ESCALATION_ANSWERED, ESCALATION_RAISED

NOBODY = "No one in the team is `{to}`; name a role's key, such as `architect`."
NOT_ON_ESCALATION = "Your run isn't on an escalation; only a run on one answers it."


async def raise_escalation(
    ctx: RunContext[Outbox],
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
    outbox = ctx.deps
    if outbox.resolve is not None and outbox.resolve(to) is None:
        raise ModelRetry(NOBODY.format(to=to))
    task = outbox.event.task if outbox.event is not None else None
    payload: dict[str, JsonValue] = {"to": to, "question": question}
    return outbox.end_run(Emitted(ESCALATION_RAISED, task=task, payload=payload))


async def answer_escalation(
    ctx: RunContext[Outbox],
    answer: Annotated[str, Field(description="Your answer, with its reason.")],
) -> str:
    """Answer the escalation your run is on, and end your run."""
    escalation = ctx.deps.event
    if escalation is None or escalation.type != ESCALATION_RAISED:
        raise ModelRetry(NOT_ON_ESCALATION)
    payload: dict[str, JsonValue] = {"reply_to": escalation.id, "answer": answer}
    return ctx.deps.end_run(Emitted(ESCALATION_ANSWERED, task=escalation.task, payload=payload))
