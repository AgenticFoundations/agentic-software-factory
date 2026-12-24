from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

CATALOG_FILE = Path(__file__).with_name("catalog.yaml")
PRIORITY_WITH_HANDLER = "an event has a priority exactly when it has a handler"
DEFERRAL_TO_NAMED_AGENT = "an event that comes with a deferral goes to a named agent"
FLOW_END_IS_RECORD = "only a record ends a flow"
UNKNOWN_SCHEDULED = "schedule names an unknown event: {schedule}"


class CatalogModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class NamedAgent(CatalogModel):
    agent: str


class AgentFromPayload(CatalogModel):
    agent_field: str


Route = Literal["supervisor", "asker", "task_assignee"] | NamedAgent | AgentFromPayload


class EventSpec(CatalogModel):
    priority: int | None = Field(default=None, ge=0, le=4)
    handler: Route | None = None
    # May come with a deferral, as the deferring agent's own next step.
    with_deferral: bool = False
    # A record a run may end with alone, when its work leaves nothing for anyone to do next.
    ends_flow: bool = False

    @model_validator(mode="after")
    def _routable(self) -> Self:
        if (self.priority is None) != (self.handler is None):
            raise ValueError(PRIORITY_WITH_HANDLER)
        if self.with_deferral and not isinstance(self.handler, NamedAgent):
            raise ValueError(DEFERRAL_TO_NAMED_AGENT)
        if self.ends_flow and self.handler is not None:
            raise ValueError(FLOW_END_IS_RECORD)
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
