# project_runtime

One per project, released as the harness (`harness/vX.Y.Z`): runs the project's agents and owns its conversations and data. Reaches only the LLM gateway and the sandbox service, and uses only its own project's sandboxes.

## Rules
- Users reach the runtime only through the control plane's forward, which reaches routes under `/public` and nothing else. Put a route there only if any user of the project may call it; everything else stays outside `/public`.
- The forward passes no credentials or cookies, and only content headers come back: don't rely on cookies, `Set-Cookie`, redirects or custom response headers.
- Each role folder has a `base.py`, a `Protocol` interface and the result types it returns, and, if the role has errors of its own, an `errors.py` with them (`ProjectRuntimeError` subclasses carrying only their `detail`). Neither imports a product or FastAPI.
- One module per product implements that interface and is the only one that imports the product's package; implementations raise the role's errors, a shared package's, or, for agent tools, the framework's workspace error; never HTTP errors.
- `api/dependencies.py` is the only place that chooses an implementation; everything else depends only on the interface, and only `capabilities/` uses sandboxes and the repository.

## Layout
One process, one event loop. Layers, highest first — a layer never imports one above it (the
import-linter contract in the root pyproject.toml enforces it): api, then chats or loop, then
agents, then engine, then tools, capabilities or skills, then interactions or run work, then workgraph,
sandboxes or the repository.
- `api/`: the thin HTTP edge — routes per resource, request and response models in `schemas.py`, each error's HTTP status in the one table in `responses.py`, and the objects built once at startup reach routes as the lifespan dependencies in `dependencies.py`; no business logic.
- `chats/`: chat with the project's chat agents over AG-UI: one turn per request, a run of the agent streamed back; it only translates between AG-UI and runs.
- `loop/`: the work loop: the event catalog, the supervisor that runs each event's handler and its own few rules, and the team, the project's agents as handlers; it only schedules, never runs git itself.
- `agents/`: the agent registry, the project's agents as the control plane defines them, each handed out with the interface everything above uses to run it.
- `engine/`: the agent loop: builds an agent from its definition, runs it on a conversation from the conversation store and saves the run.
- `tools/`: the tool registry: single tools an agent's definition lists, one tool per entry; the event tools add to the run's `RunWork`.
- `capabilities/`: the capability registry: what an agent's definition lists under capabilities (`chat`, `code_read`, `code_write`), each bringing its own tools; the code ones work in the project's sandbox, on the run's branch of the project's code.
- `skills/`: the skills the runtime ships, one folder with a `SKILL.md` each under `definitions/`, and the capability that offers an agent the ones its definition lists.
- `interactions/`: the kinds of question an agent can ask the user: each one's tool, request and response formats, and how a response becomes the tool result.
- `run_work.py`: a run's part in the work: the event it is on, the work that event carries on, the events its tools emitted, and the commit main moves to with them.
- `workgraph/`: the work graph, the events the agents talk through, the event type names code uses, and the board read from the events (board.py); SQLite today, in workgraph/sqlite.py, with its migrations.
- `sandboxes/`: the SandboxRunner interface (base.py) and its OpenSandbox implementation (opensandbox.py).
- `repository/`: the RepositoryStore interface (base.py), the project's code as git bundles, and its implementation on the data volume (files.py).
- `settings.py`: the runtime's configuration.
