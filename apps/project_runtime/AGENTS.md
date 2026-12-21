# project_runtime

One per project, released as the harness (`harness/vX.Y.Z`): runs the project's agents and owns its conversations and data. Reaches only the LLM gateway and the sandbox service, and uses only its own project's sandboxes.

## Rules
- Users reach the runtime only through the control plane's forward, which reaches routes under `/public` and nothing else. Put a route there only if any user of the project may call it; everything else stays outside `/public`.
- The forward passes no credentials or cookies, and only content headers come back: don't rely on cookies, `Set-Cookie`, redirects or custom response headers.
- Each role folder has a `base.py`, a `Protocol` interface and the result types it returns, and an `errors.py`, the role's own errors (`ProjectRuntimeError` subclasses carrying only their `detail`). Neither imports a product or FastAPI.
- One module per product implements that interface and is the only one that imports the product's package; implementations raise the role's errors (for agent tools, the framework's workspace error), never HTTP errors.
- `api/dependencies.py` is the only place that chooses an implementation; everything else depends only on the interface, and only `capabilities/` uses sandboxes.

## Layout
One process, one event loop. Layers, highest first — a layer never imports one above it (the
import-linter contract in the root pyproject.toml enforces it): api, then chats or loop, then
agents, then tools or capabilities, then workgraph or sandboxes.
- `api/`: the thin HTTP edge — routes per resource, request and response models in `schemas.py`, each error's HTTP status in the one table in `responses.py`, and the objects built once at startup reach routes as the lifespan dependencies in `dependencies.py`; no business logic.
- `chats/`: chat with the project's chat agents over AG-UI: one turn per request, streamed back; the history lives in the conversation store, never in the request.
- `loop/` (planned): the work loop: picks, claims and applies work items; never runs git itself.
- `agents/`: the agents and the definitions they are built from; its `base.py` (the Runner) comes with the run backbone.
- `tools/`: the tool registry: single tools an agent's definition lists, one tool per entry.
- `capabilities/`: the capability registry: what an agent's definition lists under capabilities (`chat`, `code_read`, `code_write`), each bringing its own tools; the code ones work in the project's sandbox.
- `workgraph/` (planned): the work graph the agents talk through; Beads today, in workgraph/beads.py (bd in server mode against the Dolt server beside the runtime).
- `sandboxes/`: the SandboxRunner interface (base.py) and its OpenSandbox implementation (opensandbox.py).
- `settings.py`: the runtime's configuration.
