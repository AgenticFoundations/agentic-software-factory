# ASF: Agentic Software Factory

Autonomous, sandboxed, multi-agent software engineering.

## Boundaries
Kubernetes, one namespace per project for its runtime; sandboxes come from the sandbox service (OpenSandbox), a standalone service. Details: `docs/architecture/overview.md`.
- Control plane: provisions projects, keeps their sandboxes in the sandbox service and forwards users to runtimes. Owns config and resources; never stores project content, never runs commands in sandboxes.
- Project runtime: runs the agents; owns the project's conversations and data; reaches only the LLM gateway and the sandbox service, and uses only its own project's sandboxes.
- Sandbox: the only place project commands run; internet access (package installs), nothing internal, no secrets.

## Stack
Python 3.12+, uv, FastAPI, Pydantic, pytest, Ruff, Pyright. Kubernetes (k3d locally). Postgres for control plane (SQLAlchemy, Alembic), SQLite per project runtime (SQLAlchemy, Alembic). Work graph: SQLite events table. Sandbox service: OpenSandbox. Agent framework: PydanticAI + Pydantic AI Harness. Requirements docs: StrictDoc. Streamed events: AG-UI. Model evals: pydantic-evals. Supervisor: plain Python.
Web UI (`apps/web`): Vite, React, strict TypeScript, pnpm, MUI with Material icons, Tailwind for layout, TanStack Router and Query, Orval for the API client. Its rules: `apps/web/AGENTS.md`.

Keep this file minimal. Add only what is needed.

## Docs
Architecture lives in `docs/` with Mermaid diagrams (components, classes, sequences, endpoints). Show the big picture of how the system is designed; leave out decision history, bug notes and small reasoning. Update the docs when the architecture changes.

## Git
Never commit or push unless the user explicitly says so.
Always fill in `.github/pull_request_template.md` (Summary, Jira, Reasoning, Changes, Checks) when creating a PR.
Branches start with the Jira key (`ASF-10-release-process`). Commit messages follow Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`).

## Releases
Two components, each with its shared packages bundled: control plane (`control-plane/vX.Y.Z`) and harness (`harness/vX.Y.Z`). Use the `release` skill.

## Code rules
- Prefer well-maintained standard libraries over custom code. Write our own only for the core problem (the harness itself).
- KISS and YAGNI first. Apply SOLID and DRY where they reduce complexity, not add it.
- `apps/` holds what we deploy, `packages/` only code more than one app imports. Both use `src/<name>/`. Start flat; group by feature (`<feature>/router.py`, `schemas.py`, `service.py`, `errors.py`, `entities.py`) once an app has several features; each app has one `dependencies.py` and one `settings.py`. Shared code never imports a feature; list new modules in the import-linter contracts.
- Services return records or plain objects; routers convert them to API schemas.
- Only an adapter imports its library (`kubernetes`, `opensandbox`), enforced by import-linter. PydanticAI is exempt: the harness is built on it.
- Local env values go in `.env`, listed in `.env.example`; never in the Makefile.
- Parse outside input once, at the edge, into Pydantic models: env only in each app's `settings.py` (ruff bans `os.environ` elsewhere), YAML and request bodies where they are read.
- Both apps serve HTTP through `asf_http` (errors, request IDs and access log, strict request bodies) and log through `asf_logging`.
- API examples go on each field (`Field(examples=...)`), never on a whole model; `tests/test_openapi_docs.py` enforces it.
- A standard protocol's messages (AG-UI) use the protocol's own models and docs; only our own fields get schemas.
- Code comments and docstrings only where the code can't speak for itself: non-obvious business rules; architectural constraints and invariants; concurrency and transaction guarantees; security-sensitive logic; workarounds for external dependencies; non-obvious performance choices; magic values. Nowhere else: never restate names, types or signatures.
- API descriptions (OpenAPI) are for readers who never see the code: concise but semantically complete for every endpoint, parameter, schema and field (meaning, format, constraints, behaviour). Never tautological.
- Comments, docstrings and API descriptions never reference other functions, endpoints or files: changing one place must never require editing another.
- No inline suppressions (`# noqa`, `# type: ignore`, `eslint-disable`, `@ts-expect-error`, allowlist pragmas): satisfy the rule in code. Only a temporary one, with a TODO linking its ticket.
- `make check` must pass; run it only before a commit or when asked.
