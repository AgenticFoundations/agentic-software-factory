# control_plane

The single control plane: only component with Docker access. Runs sandbox actions, checks permissions and approvals, owns the model request queue, hosts the human interface.

## API rules
- All endpoints under `/api/v1` (except `/healthz`). Routes in `routers/`, models in `schemas/`.
- Every endpoint documents itself for OpenAPI (Swagger/ReDoc): `summary`, `description`, typed response model, and `responses` for every status it can return (with an error model). Don't override `422`; FastAPI documents it.
- Every schema has a docstring; every field has `Field(description=..., examples=[...])`.
- `tests/test_openapi_docs.py` checks what it can statically (descriptions, examples, error models). It can't know which statuses a handler raises, so test those directly.
- Errors returned to callers never include upstream bodies; log details server-side.
