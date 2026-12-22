# ASF: Agentic Software Factory

Autonomous, sandboxed, multi-agent software engineering. Early stage: control plane API, model access and the web UI. See each folder's `AGENTS.md` for what it is for.

## Run

1. Install [uv](https://docs.astral.sh/uv/), Docker, [k3d](https://k3d.io/), Node 24+, [pnpm](https://pnpm.io/), and [bd](https://github.com/gastownhall/beads) 1.4.0 (`brew install beads`).
2. `cp .env.example .env` and set `ASF_LLM_BASE_URL` / `ASF_LLM_API_KEY` (an OpenAI-compatible gateway) and `POSTGRES_PASSWORD` (letters and digits only: it is inserted into the database URL). Sandboxes come from a running [OpenSandbox](https://github.com/opensandbox-group/OpenSandbox) service: set `ASF_SANDBOX_API_URL`, `ASF_SANDBOX_API_KEY` (and `ASF_SANDBOX_API_HOST` when it sits behind an ingress that routes by host name). Without a reachable service, new projects wait in `creating`.
3. `make install`, then `make dev`: starts a disposable dev Postgres and a local Kubernetes cluster (`k3d-asf-dev`, where projects get their namespaces), migrates the database, and runs the web UI on http://127.0.0.1:5173, the control plane on http://127.0.0.1:8000 (docs at `/docs`) and the project runtime on http://127.0.0.1:8001, all with hot reload. The runtime serves the agents of the project whose slug `ASF_DEV_PROJECT` in `.env` names: create the project first, set its slug, then restart `make dev`.
4. `curl -X POST localhost:8000/api/v1/ping-model -H 'Content-Type: application/json' -d '{}'`

`make check` runs every quality check CI runs, for the Python code and the web UI; `make fix` autofixes lint and formatting; `make help` lists all commands. Run `uv run pre-commit install` once to lint and format staged files on every commit.

## Principles

1. **Autonomous Software Factory.** A sandbox-based platform where AI agents work continuously, 24/7, with the option to self-host the entire system end-to-end.
2. **Multi-Agent Workforce.** Multiple specialized agents collaborate as a software development team, with a product manager agent serving as the direct client interface. Each agent maintains its own project-specific state and dedicated data layer for short-term and long-term memory.
3. **Agent-Native Software Engineering.** Coding standards, architectural conventions and supporting tools optimized for agent comprehension rather than human readability. Selective retrieval of module, file and function summaries without inspecting entire codebases.
4. **Model Capability Gap Reduction.** Smaller, affordable models achieve results comparable to frontier models through context precision and recall optimization, task decomposition, delegation and structured development workflows, trading execution time for intelligence.
5. **Continuous Self-Improvement.** Specialized agents work in parallel to continuously evaluate and improve code quality and architecture, so smaller models can refine their decisions iteratively rather than needing optimal solutions on the first attempt.
6. **Performance Benchmarking.** Evaluate ASF against established coding harnesses such as Codex and Claude Code, aiming for comparable or superior software quality and correctness at a lower overall development cost.

## Architecture

See [docs/](docs/README.md): components, domain model, API and flows, with diagrams.

- **Control plane:** provisions projects on Kubernetes and forwards users to them, and serves the web UI. Never stores project content.
- **Web UI** (`apps/web`): React app for projects and agents; talks only to the control plane.
- **Project runtime:** runs the agents and owns the project's conversations and data.
- **Sandbox:** the only place project commands run; no network, no secrets.
