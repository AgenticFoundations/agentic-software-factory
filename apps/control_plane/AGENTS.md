# control_plane

The single control plane: provisions projects (namespace and runtime, plus their sandboxes in the sandbox service) and forwards users to runtimes; admin. Owns project config and resources, never project content. Never runs commands in sandboxes.

## API rules
- All endpoints under `/api/v1` (except `/healthz` and `/readyz`). Unmatched paths outside `/api` serve the built web UI (`apps/web/dist`).
- Follow HTTP and OpenAPI conventions. `tests/test_openapi_docs.py` enforces ours on the generated spec; it can't see which statuses a handler raises, so test those directly.
- Operation ids are the handler function names, so name handlers for clients (`list_projects`). After any API change, regenerate the web client (`pnpm --dir apps/web generate:api`) and commit it; `make check` fails while it is stale.
- API descriptions and error messages describe what clients observe, never the implementation (no Kubernetes, namespaces, cluster); `tests/test_openapi_docs.py` enforces it.
- Features reach project resources only through the `Resources` and `SandboxProvider` interfaces, and requests read sandboxes only through `SandboxStatusReader`; only their implementations import `kubernetes` and the OpenSandbox SDK.
- Requests only record what users want (a project's `state`); the reconciler alone brings resources in line. Never provision inside a request.
- Errors: features raise a `ControlPlaneError` subclass from their `errors.py`; it carries only its `detail`. Its HTTP status is in the one table in `responses.py`, which also documents a route's errors (`error_responses(...)`). They become RFC 9457 problem details. Never include upstream bodies or internals.
- Shared objects (engine, clients, the model factory) and settings are lifespan dependencies in `dependencies.py`: built once at startup, cleaned up at shutdown, reaching routes as its `...Dep` types. Settings classes live in `settings.py`.
- A feature's router only parses and returns; logic lives in its `service.py`, errors in `errors.py`, tables in `entities.py`.
- Unbuilt endpoints `raise NotImplementedError` (a 501 problem). When a router gets its first real endpoint, declare 501 on its remaining stubs instead of the router.

## Logging
- `log = structlog.stdlib.get_logger(__name__)`, then `log.info("project_created", log_id="<new token_hex(3)>")`.
- `event` is a stable snake_case name. `log_id` is six random hex characters (`secrets.token_hex(3)`) identifying the statement: unique, never changed or reused. `tests/test_logging.py` enforces it.
- Context goes in keys, never in the message. Never log secrets, prompts or request bodies; for upstream errors log fields (`error_type`, `status_code`), not the exception, whose body can echo the prompt.
- `request_id`, path parameters (`project_id`, `agent_id`, ...), `service`, `level`, `logger` and `timestamp` (UTC) are added automatically. Output is JSON; `ASF_LOG_FORMAT=console` gives readable lines (`make dev` sets it). `ASF_LOG_LEVEL` sets the level, `ASF_LOG_LEVELS` per-logger levels (JSON); never call `setLevel` in code.
