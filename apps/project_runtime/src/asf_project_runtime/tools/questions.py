from dataclasses import dataclass
from datetime import datetime
from typing import Annotated

from pydantic import Field, JsonValue
from pydantic_ai import ModelRetry, RunContext

from asf_project_runtime.tools.outbox import Outbox
from asf_project_runtime.workgraph.base import Emitted, WorkGraph
from asf_project_runtime.workgraph.event_types import QUESTION_OPENED, QUESTION_RESOLVED

NOT_OPEN = "No open question has this id; list the open questions to find it."


@dataclass(frozen=True)
class Question:
    id: int
    question: str
    provisional_answer: str | None
    asked_at: datetime


async def open_questions(graph: WorkGraph) -> list[Question]:
    events = await graph.find(types=[QUESTION_OPENED, QUESTION_RESOLVED])
    resolved = {
        answered
        for e in events
        if e.type == QUESTION_RESOLVED and isinstance(answered := e.payload.get("question_id"), int)
    }
    return [
        Question(
            e.id,
            str(e.payload.get("question")),
            _text(e.payload.get("provisional_answer")),
            e.created_at,
        )
        for e in events
        if e.type == QUESTION_OPENED and e.id not in resolved
    ]


class QuestionTools:
    def __init__(self, graph: WorkGraph) -> None:
        self._graph = graph

    async def open_question(
        self,
        ctx: RunContext[Outbox],
        question: Annotated[str, Field(description="The question, in the user's words.")],
        provisional_answer: Annotated[
            str | None,
            Field(description="What you decided for now, if anything, so the work can go on."),
        ] = None,
    ) -> str:
        """Keep a question to go through with the user when they are back in the chat."""
        payload: dict[str, JsonValue] = {
            "question": question,
            "provisional_answer": provisional_answer,
        }
        ctx.deps.emitted.append(Emitted(QUESTION_OPENED, payload=payload))
        return "Kept; it stays open until you resolve it."

    async def list_open_questions(self) -> list[Question]:
        """The questions still to go through with the user, oldest first."""
        return await open_questions(self._graph)

    async def resolve_question(
        self,
        ctx: RunContext[Outbox],
        question_id: Annotated[int, Field(description="The question's id, as listed.")],
        answer: Annotated[str, Field(description="The user's answer.")],
    ) -> str:
        """Close an open question with the user's answer."""
        if question_id not in {q.id for q in await open_questions(self._graph)}:
            raise ModelRetry(NOT_OPEN)
        payload: dict[str, JsonValue] = {"question_id": question_id, "answer": answer}
        ctx.deps.emitted.append(Emitted(QUESTION_RESOLVED, payload=payload))
        return "Resolved."


def _text(value: JsonValue) -> str | None:
    return value if isinstance(value, str) else None
