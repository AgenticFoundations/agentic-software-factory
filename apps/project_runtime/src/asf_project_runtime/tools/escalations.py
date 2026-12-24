from typing import Annotated

from pydantic import Field, JsonValue
from pydantic_ai import RunContext

from asf_project_runtime.tools.outbox import Outbox
from asf_project_runtime.workgraph.base import Emitted
from asf_project_runtime.workgraph.event_types import ESCALATION_ANSWERED, ESCALATION_RAISED


async def raise_escalation(
    ctx: RunContext[Outbox],
    to: Annotated[
        str,
        Field(description="Who answers: a role, such as `architect`, or an agent's name."),
    ],
    question: Annotated[
        str, Field(description="The question, with what you need to know and why.")
    ],
    task: Annotated[str | None, Field(description="The task it is about, if any.")] = None,
) -> str:
    """Ask another member of the team a question only they can answer, and end your run.

    Your work goes on in a new run once they answer.
    """
    payload: dict[str, JsonValue] = {"to": to, "question": question}
    ctx.deps.emitted.append(Emitted(ESCALATION_RAISED, task=task, payload=payload))
    return "Raised; end your run now."


async def answer_escalation(
    ctx: RunContext[Outbox],
    escalation_id: Annotated[int, Field(description="The escalation's event id.")],
    answer: Annotated[str, Field(description="Your answer, with its reason.")],
) -> str:
    """Answer the escalation raised to you, and end your run."""
    payload: dict[str, JsonValue] = {"reply_to": escalation_id, "answer": answer}
    ctx.deps.emitted.append(Emitted(ESCALATION_ANSWERED, payload=payload))
    return "Answered; end your run now."
