import base64
from typing import Any

from sqlakeyset import BadBookmark, select_page, unserialize_bookmark
from sqlalchemy import Select
from sqlalchemy.exc import DataError, ProgrammingError
from sqlalchemy.orm import Session

from asf_control_plane.errors import ControlPlaneError


class InvalidCursorError(ControlPlaneError):
    status = 400
    detail = "The cursor is invalid."


def decode_cursor(cursor: str) -> str:
    # base64url: raw bookmarks contain characters that would need escaping in a query string.
    try:
        bookmark = base64.urlsafe_b64decode(cursor).decode()
        backwards = unserialize_bookmark(bookmark).backwards
    except (BadBookmark, ValueError) as exc:
        raise InvalidCursorError from exc
    # Only forward cursors are issued; a backwards one would reverse the order.
    if backwards:
        raise InvalidCursorError
    return bookmark


def encode_cursor(bookmark: str) -> str:
    return base64.urlsafe_b64encode(bookmark.encode()).decode()


def paginate(
    session: Session, query: Select[Any], limit: int, cursor: str | None
) -> tuple[list[Any], str | None]:
    bookmark = decode_cursor(cursor) if cursor else None
    try:
        page = select_page(session, query, per_page=limit, page=bookmark)
    except (BadBookmark, ValueError, DataError, ProgrammingError) as exc:
        if bookmark is None:
            raise
        # A well-formed cursor can still hold values the ordering columns can't compare.
        session.rollback()
        raise InvalidCursorError from exc
    next_cursor = encode_cursor(page.paging.bookmark_next) if page.paging.has_next else None
    return [row[0] for row in page], next_cursor
