from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

CATALOG_FILE = Path(__file__).with_name("catalog.yaml")
PRIORITY_WITH_HANDLER = "an event has a priority exactly when it has a handler"
DEFERRAL_TO_NAMED_AGENT = "an event that comes with a deferral goes to a named agent"
FLOW_END_IS_RECORD = "only a record ends a flow"
UNKNOWN_SCHEDULED = "schedule names an unknown event: {schedule}"
UNKNOWN_FLOW = "{record} ends the flow of an unknown event"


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
    # The events a run may answer with this record alone, when nothing is left for anyone to do.
    ends_flow_of: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _routable(self) -> Self:
        if (self.priority is None) != (self.handler is None):
            raise ValueError(PRIORITY_WITH_HANDLER)
        if self.with_deferral and not isinstance(self.handler, NamedAgent):
            raise ValueError(DEFERRAL_TO_NAMED_AGENT)
        if self.ends_flow_of and self.handler is not None:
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
        for record, spec in self.events.items():
            if not set(spec.ends_flow_of) <= self.events.keys():
                raise ValueError(UNKNOWN_FLOW.format(record=record))
        return self


def event_catalog() -> EventCatalog:
    return EventCatalog.model_validate(yaml.safe_load(CATALOG_FILE.read_text(encoding="utf-8")))
