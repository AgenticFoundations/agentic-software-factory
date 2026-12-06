import structlog
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from asf_control_plane.health.errors import DatabaseUnavailableError

log = structlog.stdlib.get_logger(__name__)


def check_database(session: Session) -> None:
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        log.warning("database_check_failed", log_id="216ea9", exc_info=exc)
        raise DatabaseUnavailableError from exc
