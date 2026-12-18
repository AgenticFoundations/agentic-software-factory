# http

How every ASF app answers over HTTP, set up the same way in each.

- Errors: an app raises a `ServiceError` subclass, which carries only its `detail`. The app's API layer holds one table mapping each of its errors to an HTTP status; `add_problem_handlers` turns them into RFC 9457 problem details, and `error_responses` documents a route's errors from the same table.
- Logging: `configure_logging` sets up structlog JSON output from `ASF_LOG_*` env vars (format, level, per-logger levels); `add_request_logging` adds the request ID (taken from `X-Request-ID` when the caller sends one) and the access log.
