import logging
import time
from typing import Literal

import structlog
from asgi_correlation_id import CorrelationIdMiddleware, correlation_id
from fastapi import FastAPI, Request
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from structlog.typing import EventDict, Processor, WrappedLogger

HANDLER_NAME = "asf"

log = structlog.stdlib.get_logger(__name__)

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class LogSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASF_LOG_")

    format: Literal["json", "console"] = "json"
    level: LogLevel = "INFO"
    levels: dict[str, LogLevel] = {}

    @field_validator("levels")
    @classmethod
    def keep_default_levels(cls, levels: dict[str, LogLevel]) -> dict[str, LogLevel]:
        return cls.model_fields["levels"].get_default(call_default_factory=True) | levels


def configure_logging(service: str, settings: LogSettings) -> None:
    def add_service_and_request_id(
        _logger: WrappedLogger, _method: str, event_dict: EventDict
    ) -> EventDict:
        event_dict["service"] = service
        if request_id := correlation_id.get():
            event_dict["request_id"] = request_id
        return event_dict

    shared: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        add_service_and_request_id,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True, key="timestamp"),
    ]
    structlog.configure(
        processors=[*shared, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
    )
    renderer = (
        [structlog.processors.format_exc_info, structlog.processors.JSONRenderer()]
        if settings.format == "json"
        else [structlog.dev.ConsoleRenderer(exception_formatter=structlog.dev.plain_traceback)]
    )
    handler = logging.StreamHandler()
    handler.set_name(HANDLER_NAME)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared,
            processors=[structlog.stdlib.ProcessorFormatter.remove_processors_meta, *renderer],
        )
    )
    root = logging.getLogger()
    root.handlers = [h for h in root.handlers if h.get_name() != HANDLER_NAME] + [handler]
    root.setLevel(settings.level)
    for name, level in settings.levels.items():
        logging.getLogger(name).setLevel(level)
    logging.getLogger("uvicorn").handlers = []
    logging.getLogger("uvicorn").propagate = True
    logging.getLogger("uvicorn.access").disabled = True


def add_request_logging(app: FastAPI) -> None:
    # Last added runs first: the request id is set before the access line is written.
    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(CorrelationIdMiddleware)


async def bind_path_params(request: Request) -> None:
    # async: FastAPI runs sync dependencies on a copy of the context, which would drop this.
    structlog.contextvars.bind_contextvars(**request.path_params)


class AccessLogMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        status = 500

        async def send_recording_status(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_recording_status)
        except BaseException:
            # Also when a stream breaks after its 200 headers were sent.
            status = 500
            raise
        finally:
            log.info(
                "request_completed",
                log_id="a8f980",
                method=scope["method"],
                path=scope["path"],
                status=status,
                duration_ms=round((time.perf_counter() - started) * 1000, 1),
            )
