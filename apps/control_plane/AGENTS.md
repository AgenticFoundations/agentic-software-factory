# control_plane

The single control plane: provisions projects (namespace, runtime, sandbox pool) and forwards users to runtimes; model proxy; admin. Owns project config and resources, never project content. Never execs into sandboxes.

## API rules
- All endpoints under `/api/v1` (except `/healthz`). Routes in `routers/`, models in `schemas/`.
- Every endpoint documents itself for OpenAPI (Swagger/ReDoc): `summary`, `description`, typed response model, and `responses` for every status it can return.
- Follow HTTP and OpenAPI conventions. Create returns `201` with the created resource and a `Location` header. Lists are cursor-paginated: `limit` + `cursor` query, `items` + `next_cursor` response.
- Every schema has a docstring; every field has `Field(description=..., examples=[...])`.
- `tests/test_openapi_docs.py` checks the spec statically: descriptions, examples, error models, `Location`, pagination, tags. It can't know which statuses a handler raises, so test those directly. New API conventions become checks there, not prose.
- Every error is RFC 9457 problem details (`application/problem+json`): raise `HTTPException`, document it with `error_response`. Never include upstream bodies or internals; log details server-side.
