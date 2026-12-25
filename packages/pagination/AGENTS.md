# pagination

Cursor pagination, the same in every app: `params` holds a list route's query (`PageParams`) and its response base (`Page`); `keyset.paginate` pages a SQLAlchemy query with sqlakeyset, handing out opaque cursors. `errors.InvalidCursorError`, for a cursor nobody issued, lives apart from the query code, so an app can name it where it may not import SQLAlchemy.
