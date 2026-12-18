from typing import Any

from pydantic import BaseModel, ConfigDict

CONTACT = {
    "name": "Agentic Software Factory",
    "url": "https://github.com/AgenticFoundations/agentic-software-factory",
}
SERVERS: list[dict[str, Any]] = [{"url": "/", "description": "The host serving this document."}]


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
