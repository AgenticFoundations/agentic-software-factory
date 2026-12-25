from collections.abc import AsyncIterator
from typing import Any

import structlog
from ag_ui.core import BaseEvent
from asf_http.problems import ServiceError
from asf_model_client import MaxTokensReachedError, PromptTooLongError
from pydantic_ai.exceptions import RunCancelled, RunTimedOut, UsageLimitExceeded
from pydantic_ai.ui.ag_ui import AGUIEventStream

log = structlog.stdlib.get_logger(__name__)

TURN_FAILED = "The agent failed during this turn; send the message again."
TURN_TOO_LONG = "The agent ran out of time or steps on this turn; ask for a smaller step."
ANSWER_TOO_LONG = "The agent's answer ran past its length limit; ask for a smaller step."
CONVERSATION_TOO_LONG = "This conversation is longer than the model can read; start a new one."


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


def _public(error: Exception) -> Exception:
    if isinstance(error, MaxTokensReachedError):
        return RuntimeError(ANSWER_TOO_LONG)
    if isinstance(error, PromptTooLongError):
        return RuntimeError(CONVERSATION_TOO_LONG)
    if isinstance(error, ServiceError):
        return RuntimeError(error.detail)
    if isinstance(error, (RunTimedOut, UsageLimitExceeded)):
        return RuntimeError(TURN_TOO_LONG)
    log.error("chat_turn_failed", log_id="5c1e9a", error_type=type(error).__name__)
    return RuntimeError(TURN_FAILED)
