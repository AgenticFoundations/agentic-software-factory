from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated

from pydantic import Field, JsonValue
from pydantic_ai import ModelRetry, RunContext

from asf_project_runtime.tools.run_work import RunWork
from asf_project_runtime.workgraph.base import Emitted
from asf_project_runtime.workgraph.event_types import REQUIREMENTS_DRAFTED, REQUIREMENTS_FINALIZED

# The user owns the requirements, so they change only in the chat with them.
CHAT_ONLY = "Requirements change only in the chat with the user; end this run as your event asks."


class RequirementsTools:
    def __init__(self, draft_timeout: Callable[[], timedelta]) -> None:
        self._draft_timeout = draft_timeout

    async def record_requirements_draft(
        self,
        ctx: RunContext[RunWork],
        document: Annotated[str, Field(description="The document's path in the workspace.")],
        commit: Annotated[str, Field(description="The commit that holds the change.")],
        changed_ids: Annotated[
            list[str],
            Field(
                description="The ids of the requirements added or edited since the last hand-over."
            ),
        ],
    ) -> str:
        """Record a change to a requirements document, once it is committed.

        Unless the user confirms it first, or a newer draft follows, the team starts on it once
        the project's waiting time has passed.
        """
        if ctx.deps.event is not None:
            raise ModelRetry(CHAT_ONLY)
        not_before = datetime.now(UTC) + self._draft_timeout()
        payload = _payload(document, commit, changed_ids)
        return ctx.deps.add(Emitted(REQUIREMENTS_DRAFTED, payload=payload, not_before=not_before))

    async def finalize_requirements(
        self,
        ctx: RunContext[RunWork],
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
        if ctx.deps.event is not None:
            raise ModelRetry(CHAT_ONLY)
        return ctx.deps.add(
            Emitted(REQUIREMENTS_FINALIZED, payload=_payload(document, commit, changed_ids))
        )


def _payload(document: str, commit: str, changed_ids: list[str]) -> dict[str, JsonValue]:
    changed: list[JsonValue] = [*changed_ids]
    return {"document": document, "commit": commit, "changed_ids": changed}
