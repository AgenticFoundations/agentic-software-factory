from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

EXAMPLE_PROJECT_ID = "0b7d6c1e-4a52-4d8f-9a39-1f0c2e7b9d11"
EXAMPLE_AGENT_ID = "5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f"
EXAMPLE_SANDBOX_ID = "6cbe5d2f-18e0-432d-acc5-78a844597e39"
EXAMPLE_CURSOR = "PnM6ZGVtbw=="

ProjectId = Annotated[UUID, Field(examples=[EXAMPLE_PROJECT_ID])]
AgentId = Annotated[UUID, Field(examples=[EXAMPLE_AGENT_ID])]
SandboxId = Annotated[str, Field(examples=[EXAMPLE_SANDBOX_ID])]
Timestamp = Annotated[datetime, Field(examples=["2026-12-04T10:00:00Z"])]

ProjectState = Literal[
    "creating", "active", "stopping", "stopped", "starting", "deleting", "deleted"
]
# Caps one project's share of the platform's capacity.
MIN_SANDBOXES = 1
MAX_SANDBOXES = 10

MIN_DRAFT_TIMEOUT_MINUTES = 5
MAX_DRAFT_TIMEOUT_MINUTES = 1440
DEFAULT_DRAFT_TIMEOUT_MINUTES = 60

# Up to 40: names derived from a slug (`asf-<slug>`, `<key>-<n>`) must fit 63-character limits.
SLUG_PATTERN = r"^[a-z0-9]([a-z0-9-]{0,38}[a-z0-9])?$"
SLUG_FORMAT = (
    "Lowercase letters, digits and dashes, 1-40 characters, starting and ending alphanumeric."
)


class Page(BaseModel):
    next_cursor: str | None = Field(
        description="Opaque cursor for retrieving the next page. "
        "Null if no further results are available.",
        examples=[EXAMPLE_CURSOR],
    )
