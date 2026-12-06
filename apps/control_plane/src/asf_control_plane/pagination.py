import base64
from typing import Any

from sqlakeyset import BadBookmark, select_page
from sqlalchemy import Select
from sqlalchemy.orm import Session

from asf_control_plane.errors import DomainError


class InvalidCursorError(DomainError):
    status = 400
    detail = "The cursor is invalid."


def paginate(
    session: Session, query: Select[Any], limit: int, cursor: str | None
) -> tuple[list[Any], str | None]:
    # base64url: raw bookmarks contain characters that would need escaping in a query string.
    try:
        bookmark = base64.urlsafe_b64decode(cursor).decode() if cursor else None
        page = select_page(session, query, per_page=limit, page=bookmark)
    except (BadBookmark, ValueError) as exc:
        raise InvalidCursorError from exc
    next_cursor = (
        base64.urlsafe_b64encode(page.paging.bookmark_next.encode()).decode()
        if page.paging.has_next
        else None
    )
    return [row[0] for row in page], next_cursor
