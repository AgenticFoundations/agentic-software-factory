# pagination

Cursor pagination, the same in every app. Only `keyset` imports SQLAlchemy, so an app's API layer can use `params` and `errors` where it may not import SQLAlchemy.
