from typing import Any, ClassVar

from pydantic_ai.capabilities import CombinedCapability

from asf_project_runtime.interactions.catalog import INTERACTIONS


class ChatCapability(CombinedCapability[Any]):
    TOOL_NAMES: ClassVar[tuple[str, ...]] = tuple(INTERACTIONS)

    def __init__(self) -> None:
        super().__init__([kind.capability() for kind in INTERACTIONS.values()])
