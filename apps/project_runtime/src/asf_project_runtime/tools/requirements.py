from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated

from pydantic import Field, JsonValue
from pydantic_ai import RunContext

from asf_project_runtime.tools.outbox import Outbox
from asf_project_runtime.workgraph.base import Emitted
from asf_project_runtime.workgraph.event_types import REQUIREMENTS_DRAFTED, REQUIREMENTS_FINALIZED

RECORDED = "Recorded."


class RequirementsTools:
    def __init__(self, draft_timeout: Callable[[], timedelta]) -> None:
        self._draft_timeout = draft_timeout

    async def record_requirements_draft(
        self,
        ctx: RunContext[Outbox],
        document: Annotated[str, Field(description="The document's path in the workspace.")],
        commit: Annotated[str, Field(description="The commit that holds the change.")],
        changed_ids: Annotated[
            list[str], Field(description="The ids of the requirements the change added or edited.")
        ],
    ) -> str:
        """Record a change to a requirements document, once it is committed.

        Unless the user confirms it first, or a newer draft follows, the team starts on it once
        the project's waiting time has passed.
        """
        not_before = datetime.now(UTC) + self._draft_timeout()
        payload = _payload(document, commit, changed_ids)
        ctx.deps.emitted.append(
            Emitted(REQUIREMENTS_DRAFTED, payload=payload, not_before=not_before)
        )
        return RECORDED

    async def finalize_requirements(
        self,
        ctx: RunContext[Outbox],
        document: Annotated[str, Field(description="The document's path in the workspace.")],
        commit: Annotated[str, Field(description="The commit that holds the confirmed document.")],
        changed_ids: Annotated[
            list[str],
            Field(
                description="The ids of the requirements added or edited since the last hand-over."
            ),
        ],
    ) -> str:
        """Hand the requirements the user confirmed to the team, which designs and builds them."""
        ctx.deps.emitted.append(
            Emitted(REQUIREMENTS_FINALIZED, payload=_payload(document, commit, changed_ids))
        )
        return RECORDED


def _payload(document: str, commit: str, changed_ids: list[str]) -> dict[str, JsonValue]:
    changed: list[JsonValue] = [*changed_ids]
    return {"document": document, "commit": commit, "changed_ids": changed}
