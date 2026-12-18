# http

How every ASF app answers over HTTP, set up the same way in each.

- Errors: an app raises a `ServiceError` subclass, which carries only its `detail`. The app's API layer holds one table mapping each of its errors to an HTTP status; `add_problem_handlers` turns them into RFC 9457 problem details, and `error_responses` documents a route's errors from the same table.
- Request logging: `add_request_logging` gives each request an ID and one access line, and binds the ID to every line logged during the request; `bind_path_params` adds the path parameters. Log setup itself is `asf_logging`'s.
- API basics: `RequestModel`, the base of every request body, refuses unknown fields; `CONTACT` and `SERVERS` describe every app's OpenAPI document.
