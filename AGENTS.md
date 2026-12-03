# ASF: Agentic Software Factory

Autonomous, sandboxed, multi-agent software engineering.

## Boundaries
- Control plane: the only component with Docker access.
- Project runtime: thinks and decides; never runs project commands.
- Sandbox: the only place project commands run; no network, no secrets.

## Stack
Python 3.12+, uv, FastAPI, Pydantic, pytest, Ruff, Pyright. Postgres for control plane, SQLite per project runtime. Agents: PydanticAI. Workflows: LangGraph. Supervisor: plain Python.
Frontend (later): Vite, React, TypeScript, React Spectrum with its supported icons only.

Keep this file minimal. Add only what is needed.

## Git
Never commit or push unless the user explicitly says so.
Always fill in `.github/pull_request_template.md` (Summary, Jira, Reasoning, Changes, Checks) when creating a PR.
Branches start with the Jira key (`ASF-10-release-process`). Commit messages follow Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`).

## Releases
Two components, each with its shared packages bundled: control plane (`control-plane/vX.Y.Z`) and harness (`harness/vX.Y.Z`). Use the `release` skill.

## Code rules
- Prefer well-maintained standard libraries over custom code. Write our own only for the core problem (the harness itself).
- KISS and YAGNI first. Apply SOLID and DRY where they reduce complexity, not add it.
- `make check` must pass: lint, format, types, dead code, complexity, duplication, import boundaries, dependencies, tests (80% coverage).
