# Project runtime

The runtime runs one project's agents and owns the project's conversations and data. It runs one per project, in the project's namespace, is released as the harness, and the control plane forwards users to it.

## Roles and today's products

The runtime talks to roles, not products. Each role has exactly one adapter file that imports its product, so swapping a product means rewriting that one file:

| Role | Today's product |
|---|---|
| **Work graph** — the issues, dependencies, comments and claims the agents talk through | Beads: bd 1.4.0 in server mode against a Dolt SQL server sidecar in the runtime pod |
| **Sandbox service** — where the project's commands run | OpenSandbox |
| **Agent framework** | PydanticAI + Pydantic AI Harness |

## The Dolt sidecar and bd server mode

Several agents write to the work graph at the same time, and embedded Dolt allows one writer, so the runtime pod runs a Dolt SQL server sidecar beside the runtime. It listens on 127.0.0.1 only, and its data lives on the runtime volume. bd connects to it in server mode (`bd init --server --external`), with the password from the environment. The runtime image ships bd 1.4.0, installed with the release's own checksum verification.

```mermaid
flowchart LR
    cp["Control plane"] -->|"forwards users"| rt["Project runtime<br/>api + agents"]
    subgraph pod["Runtime pod"]
        rt -->|"commands via Workspaces"| obs["OpenSandboxWorkspaces"]
        rt -->|"bd, server mode"| dolt[("Dolt sidecar<br/>127.0.0.1<br/>runtime volume")]
    end
    rt -->|"model calls"| gw[(LLM gateway)]
    obs -->|"SDK"| sbs["Sandbox service"]
    sbs --> sbx["Sandbox<br/>sandbox image"]
    sbx -->|"clone, push"| gh[(GitHub)]
```

The api talks to sandboxes only through the `Workspaces` interface (`base.py`); `main.py` is the
only place that picks the OpenSandbox implementation, so moving off OpenSandbox means adding one
module and changing that one choice.

## Layout

One process, one event loop. Layers, highest first — a layer never imports one above it (the import-linter contract enforces it): api, then chats or the work loop, then agents, then tools, then workgraph or sandboxes. Each role folder carries a `base.py` interface that imports no product; one module per product implements it, and `main.py` is the only place that chooses one.

- `api/`: the thin HTTP edge — routes per resource, request and response models in `schemas.py`; no business logic.
- `chats/`: user chats with the project's agents: starting background runs, streaming their events.
- `loop/`: the work loop: picks, claims and applies work items; never runs git itself.
- `agents/`: the agents and the definitions they are loaded from.
- `tools/`: the tools agents can call.
- `workgraph/`: the work graph the agents talk through; Beads today, in workgraph/beads.py.
- `sandboxes/`: the Workspaces interface (base.py) and its OpenSandbox implementation (opensandbox.py).
- `settings.py`: the runtime's configuration.

## The sandbox image

Agents' work runs in sandboxes built from the sandbox image: the OpenSandbox execd server plus the toolchain agents need — git, Python, uv, Node and pnpm, StrictDoc. The image carries internet access for package installs and nothing internal.

## Boundaries

- The runtime reaches only the LLM gateway and the sandbox service.
- Sandboxes have internet access but no readable secrets.
- The product repository never holds runtime state.