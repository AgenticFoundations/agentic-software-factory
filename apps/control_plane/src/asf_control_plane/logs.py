import logging
import time
from collections.abc import Awaitable, Callable

import structlog
from asgi_correlation_id import correlation_id
from fastapi import Request, Response
from structlog.typing import EventDict, WrappedLogger

SERVICE = "control-plane"

log = structlog.stdlib.get_logger(__name__)


def add_request_context(_logger: WrappedLogger, _method: str, event_dict: EventDict) -> EventDict:
    event_dict["service"] = SERVICE
    if request_id := correlation_id.get():
        event_dict["request_id"] = request_id
    return event_dict


def configure_logging(*, json_output: bool) -> None:
    shared: list[structlog.typing.Processor] = [
        structlog.contextvars.merge_contextvars,
        add_request_context,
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
        if json_output
        else [structlog.dev.ConsoleRenderer(exception_formatter=structlog.dev.plain_traceback)]
    )
    handler = logging.StreamHandler()
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared,
            processors=[structlog.stdlib.ProcessorFormatter.remove_processors_meta, *renderer],
        )
    )
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    # Library loggers (uvicorn, SQLAlchemy) go through the same handler, so every line has
    # one format. uvicorn's own access log is replaced by the app's request_completed line.
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers = []
        logging.getLogger(name).propagate = True
    logging.getLogger("uvicorn.access").disabled = True


async def bind_path_params(request: Request) -> None:
    # async: FastAPI runs sync dependencies on a copy of the context, which would drop this.
    structlog.contextvars.bind_contextvars(**request.path_params)


async def log_request(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    structlog.contextvars.clear_contextvars()
    started = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
    finally:
        log.info(
            "request_completed",
            log_id="a8f980",
            method=request.method,
            path=request.url.path,
            status=status,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
            **request.path_params,
        )
    return response
