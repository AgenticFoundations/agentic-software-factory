# pagination

Cursor pagination over SQLAlchemy queries, the same in every app: `keyset.paginate` pages a query with sqlakeyset and hands out opaque cursors; `errors.InvalidCursorError` is the one error for a cursor nobody issued, which each app maps to `400`. The error lives apart from the query code, so an app can name it where it may not use SQLAlchemy.
