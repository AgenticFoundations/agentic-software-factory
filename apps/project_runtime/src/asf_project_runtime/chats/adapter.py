from collections.abc import AsyncIterator
from functools import cached_property
from typing import Any

import structlog
from ag_ui.core import BaseEvent, RunAgentInput
from asf_http.problems import ServiceError
from asf_model_client import MaxTokensReachedError
from pydantic_ai.exceptions import RunCancelled, RunTimedOut, UsageLimitExceeded, UserError
from pydantic_ai.toolsets import AbstractToolset
from pydantic_ai.ui import UIEventStream
from pydantic_ai.ui.ag_ui import AGUIAdapter, AGUIEventStream

log = structlog.stdlib.get_logger(__name__)

TURN_FAILED = "The agent failed during this turn; send the message again."
TURN_TOO_LONG = "The agent ran out of time or steps on this turn; ask for a smaller step."
ANSWER_TOO_LONG = "The agent's answer ran past its length limit; ask for a smaller step."


class ChatEventStream(AGUIEventStream[None, Any]):
    # The stream reports an error as its text, and a model error's text carries the gateway's
    # response body, which can echo the prompt: the client gets a fixed message instead.
    async def on_error(self, error: Exception) -> AsyncIterator[BaseEvent]:
        async for event in super().on_error(_public(error)):
            yield event

    # AG-UI ends a cancelled run quietly; one that ran out of time failed, and the user is told.
    async def on_cancelled(self, cancelled: RunCancelled) -> AsyncIterator[BaseEvent]:
        events = (
            self.on_error(cancelled)
            if isinstance(cancelled, RunTimedOut)
            else super().on_cancelled(cancelled)
        )
        async for event in events:
            yield event


class ChatAdapter(AGUIAdapter[None, Any]):
    # An agent's tools come from its definition; the ones a client sends never reach the model.
    @cached_property
    def toolset(self) -> AbstractToolset[None] | None:
        return None

    def build_event_stream(self) -> UIEventStream[RunAgentInput, BaseEvent, None, Any]:
        return ChatEventStream(
            self.run_input,
            accept=self.accept,
            ag_ui_version=self.ag_ui_version,
            include_usage=self.include_usage,
            manage_system_prompt=self.manage_system_prompt,
            preserve_file_data=self.preserve_file_data,
        )


def _public(error: Exception) -> Exception:
    if isinstance(error, MaxTokensReachedError):
        return RuntimeError(ANSWER_TOO_LONG)
    if isinstance(error, ServiceError):
        return RuntimeError(error.detail)
    if isinstance(error, (RunTimedOut, UsageLimitExceeded)):
        return RuntimeError(TURN_TOO_LONG)
    # PydanticAI's own refusals, such as a conversation another request changed meanwhile, are
    # written for the client.
    if isinstance(error, UserError):
        return error
    log.error("chat_turn_failed", log_id="5c1e9a", error_type=type(error).__name__)
    return RuntimeError(TURN_FAILED)
