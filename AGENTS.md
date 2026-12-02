# ASF: Agentic Software Factory

Autonomous, sandboxed, multi-agent software engineering.

## Boundaries
- Control plane: the only component with Docker access.
- Project runtime: thinks and decides; never runs project commands.
- Sandbox: the only place project commands run; no network, no secrets.

## Stack
Python 3.12+, uv, FastAPI, Pydantic, pytest, Ruff, Pyright. Postgres for control plane, SQLite per project runtime. Own agent loop (no LangGraph).

Keep this file minimal. Add only what is needed.
