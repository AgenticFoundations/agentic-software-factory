from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from asf_contracts.capabilities import CapabilityNames
from asf_contracts.tools import ToolNames
from pydantic import BaseModel, Field, WithJsonSchema
from pydantic.json_schema import SkipJsonSchema

from asf_project_runtime.workgraph.board import TaskStatus

AgentId = Annotated[UUID, Field(examples=["5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f"])]


class HealthResponse(BaseModel):
    """A passing health check."""

    status: Literal["ok"] = Field(
        description="`ok`: the runtime is serving requests.", examples=["ok"]
    )


class ProjectAgent(BaseModel):
    """An agent added to the project."""

    id: AgentId = Field(description="The agent's id in the project.")
    agent_key: str = Field(
        description="Key of the agent definition it is an instance of.", examples=["greeting"]
    )
    name: str = Field(description="Name unique within the project.", examples=["greeting-1"])
    system_prompt: str = Field(
        description="Instructions the agent starts every task with.",
        examples=["You are the greeting agent of a software project."],
    )
    tools: ToolNames
    capabilities: CapabilityNames


class ProjectAgentList(BaseModel):
    """The agents the runtime serves."""

    items: list[ProjectAgent] = Field(description="Agents ordered by name.")


class OpenQuestion(BaseModel):
    """A question the product manager keeps to go through with the user."""

    id: int = Field(description="The question's id, unique in the project.", examples=[42])
    question: str = Field(
        description="The question, worded for the user.",
        examples=["Should members be able to book for a guest?"],
    )
    provisional_answer: str | None = Field(
        description="What the product manager decided for now so the work goes on; `null` if "
        "nothing yet.",
        examples=["Not for now: members book only for themselves."],
    )
    asked_at: datetime = Field(
        description="When it was asked, in ISO 8601 with its UTC offset.",
        examples=["2026-12-24T12:00:00Z"],
    )


class OpenQuestionList(BaseModel):
    """The questions the product manager still has for the user."""

    items: list[OpenQuestion] = Field(description="Open questions, oldest first.")


class Task(BaseModel):
    """A task on the board: a piece of the design a developer builds and reviewers approve."""

    id: str = Field(
        description="The task's id, unique in the project: 8 lowercase hex characters.",
        examples=["3f9a1c2e"],
    )
    title: str = Field(
        description="What the task delivers, in a few words.", examples=["Book a court"]
    )
    description: str = Field(
        description="The parts of the design it builds, the files it creates or changes, and the "
        "names, inputs and outputs other tasks rely on.",
        examples=["The booking form and its API route, in `app/bookings/`."],
    )
    acceptance_criteria: list[str] = Field(
        description="Scenarios that prove it, each naming the requirement it meets.",
        examples=[["A member books a free court and sees it in their bookings (BOOK-FR-003)."]],
    )
    requirement_ids: list[str] = Field(
        description="The ids of the requirements it meets.", examples=[["BOOK-FR-003"]]
    )
    status: TaskStatus = Field(
        description="`to_do`: planned, or assigned but not yet taken up; `in_progress`: its "
        "developer works on it, or it is in review; `blocked`: its developer stopped, for "
        "`blocked_reason`, until the plan changes it; `done`: merged into main.",
        examples=["in_progress"],
    )
    assignee: str | None = Field(
        description="Name of the developer agent holding it; `null` when nobody does, as once it "
        "is blocked or done.",
        examples=["developer-1"],
    )
    blocked_reason: str | None = Field(
        description="Why its developer stopped; `null` unless it is blocked.",
        examples=[None],
    )


class TaskList(BaseModel):
    """The project's board."""

    items: list[Task] = Field(description="Tasks in the order they were planned.")


EXAMPLE_CURSOR = "Pmk6NDI="


class PageQuery(BaseModel):
    limit: int = Field(
        default=50, ge=1, le=100, description="Maximum items per page.", examples=[50]
    )
    # Omitted rather than null when absent, so generated clients never send `cursor=null`.
    cursor: str | SkipJsonSchema[None] = Field(
        default=None,
        max_length=512,
        description="`next_cursor` from the previous page; omit for the first page.",
        examples=[EXAMPLE_CURSOR],
    )


class ProjectEvent(BaseModel):
    """Something that happened in the project's work, as the agents and the work loop record it."""

    id: int = Field(
        description="The event's id, unique in the project and ascending in the order events "
        "happened.",
        examples=[42],
    )
    type: str = Field(
        description="What happened, as `<who>.<subject>.<what happened>` in lowercase with "
        "underscores; `<who>` is a role, `any` when any agent may emit it, or `user` or "
        "`schedule`. New types may appear.",
        examples=["any.escalation.raised"],
    )
    emitted_by: str = Field(
        description="Name of the agent whose run recorded it, or `user` or `supervisor` (the work "
        "loop itself).",
        examples=["developer-1"],
    )
    handler: str | None = Field(
        description="Name of the agent, or `supervisor`, that acts on it; `null` for a record "
        "nobody acts on, such as a task created.",
        examples=["architect-1"],
    )
    task: str | None = Field(
        description="Id of the task it concerns, as the board gives it; `null` when it concerns "
        "none.",
        examples=["3f9a1c2e"],
    )
    payload: dict[str, Any] = Field(
        description="What it carries, as its type defines: for example `question` and `to` on an "
        "escalation raised, `answer` on one answered, `reason` on a deferral, a block or "
        "finalized requirements (`confirmed` or `timeout`).",
        examples=[{"to": "architect", "question": "Which database should bookings use?"}],
    )
    created_at: datetime = Field(
        description="When it was recorded, in ISO 8601 with its UTC offset.",
        examples=["2026-12-24T09:30:00Z"],
    )


class ProjectEventPage(BaseModel):
    """A page of the project's timeline."""

    items: list[ProjectEvent] = Field(description="Events, newest first.")
    next_cursor: str | None = Field(
        description="Opaque cursor for the next, older page; `null` on the last page.",
        examples=[EXAMPLE_CURSOR],
    )


AG_UI_MESSAGE = {
    "type": "object",
    "externalDocs": {
        "description": "AG-UI `Message`",
        "url": "https://docs.ag-ui.com/concepts/messages",
    },
}


class ChatHistory(BaseModel):
    """A conversation with an agent, up to its last finished turn."""

    # AG-UI's own messages, already in their wire form: the protocol documents them.
    messages: Annotated[
        list[dict[str, Any]], WithJsonSchema({"type": "array", "items": AG_UI_MESSAGE})
    ] = Field(
        description=(
            "The conversation's messages, oldest first, as AG-UI messages. An assistant message "
            "whose tool call has no `tool` message after it is a question still open. Ids are the "
            "same on every load but not those the turns sent or streamed: replace the messages a "
            "client holds with these rather than merging them."
        ),
        examples=[
            [
                {"id": "01a29bdf-722d-7721-a62d-aeff3423b6d5-0", "role": "user", "content": "Hi"},
                {
                    "id": "01a29bdf-722d-7721-a62d-af000d0c59c6-0",
                    "role": "assistant",
                    "content": "Hello, how can I help?",
                },
            ]
        ],
    )
    last_run_id: str | None = Field(
        description=(
            "The run the conversation last ended with: the client's next turn sends it as "
            "`parentRunId`. Null only for a conversation saved without run ids, whose next turn "
            "sends no `parentRunId`."
        ),
        examples=["0a6f9e2c-5b1d-4c3e-8f7a-2d9b4e6c1a3f"],
    )
