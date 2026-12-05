# control_plane

The single control plane: provisions projects (namespace, runtime, sandbox pool) and forwards users to runtimes; model proxy; admin. Owns project config and resources, never project content. Never execs into sandboxes.

## API rules
- All endpoints under `/api/v1` (except `/healthz` and `/readyz`). Routes in `routers/`, models in `schemas/`.
- Follow HTTP and OpenAPI conventions. `tests/test_openapi_docs.py` enforces ours on the generated spec; it can't see which statuses a handler raises, so test those directly.
- Errors: raise `HTTPException`; it becomes RFC 9457 problem details. Never include upstream bodies or internals; log details server-side.
- Unbuilt endpoints `raise NotImplementedError` (a 501 problem). When a router gets its first real endpoint, declare 501 on its remaining stubs instead of the router.
