# logging

How every ASF process logs: structured JSON lines (structlog), the same in each.

- `configure_logging(service, settings)` reads `ASF_LOG_*` (format, level, per-logger levels) and is called once at startup. Levels the environment sets add to the app's defaults. Never call `setLevel` in code.
- Context bound with `structlog.contextvars` (request IDs, path parameters) appears on every line logged while it is bound.
