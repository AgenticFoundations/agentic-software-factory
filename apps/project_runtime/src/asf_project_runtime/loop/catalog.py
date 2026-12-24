from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

CATALOG_FILE = Path(__file__).with_name("catalog.yaml")
PRIORITY_WITH_HANDLER = "an event has a priority exactly when it has a handler"
UNKNOWN_SCHEDULED = "schedule names an unknown event: {schedule}"


class CatalogModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Agent(CatalogModel):
    agent: str


class AgentInPayload(CatalogModel):
    # The payload field that names the agent.
    agent_in: str


Route = Literal["supervisor", "asker", "task_owner"] | Agent | AgentInPayload


class EventSpec(CatalogModel):
    priority: int | None = Field(default=None, ge=0, le=4)
    handler: Route | None = None
    # May come with a deferral, as the deferring agent's own next step.
    reopens: bool = False

    @model_validator(mode="after")
    def _priority_with_handler(self) -> Self:
        if (self.priority is None) != (self.handler is None):
            raise ValueError(PRIORITY_WITH_HANDLER)
        return self


class Schedule(CatalogModel):
    every: int = Field(ge=1)
    of: str
    append: str


class EventCatalog(CatalogModel):
    events: dict[str, EventSpec]
    schedules: tuple[Schedule, ...] = ()

    @model_validator(mode="after")
    def _schedules_name_known_events(self) -> Self:
        for schedule in self.schedules:
            if schedule.of not in self.events or schedule.append not in self.events:
                raise ValueError(UNKNOWN_SCHEDULED.format(schedule=schedule))
        return self


def event_catalog() -> EventCatalog:
    return EventCatalog.model_validate(yaml.safe_load(CATALOG_FILE.read_text(encoding="utf-8")))
