from typing import Any

from pydantic import BaseModel, ConfigDict, Field

EXAMPLE_PROJECT_ID = "0b7d6c1e-4a52-4d8f-9a39-1f0c2e7b9d11"
EXAMPLE_AGENT_ID = "5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f"
EXAMPLE_SANDBOX_NAME = "6cbe5d2f-18e0-432d-acc5-78a844597e39"
EXAMPLE_TIME = "2026-12-04T10:00:00Z"


def example(value: dict[str, Any]) -> ConfigDict:
    return ConfigDict(json_schema_extra={"examples": [value]})


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Page(BaseModel):
    next_cursor: str | None = Field(
        description="Opaque cursor for retrieving the next page. "
        "Null if no further results are available."
    )
