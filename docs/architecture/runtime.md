# Project runtime

The runtime runs one project's agents and owns the project's conversations and data. It runs one per project, in the project's namespace, is released as the harness, and the control plane forwards users to it.

## Agents

The runtime reads its agents from the `agents` ConfigMap the control plane publishes. An agent whose permission policy or tools this harness doesn't know is not served; the project's other agents are.

An agent run is a PydanticAI `Agent` with the Harness `Coder` capability: file tools (`read_file`, `write_file`, `edit_file`, `list_files`, `grep`) and a `shell` tool, all working in one of the project's sandboxes. A named agent gets only the tools its definition lists, and an agent without tools gets no coding capability at all. The runtime picks the sandbox, attaches it as the run's workspace backend through the `SandboxRunner` interface, runs the agent, and reports the answer with the tool calls it made. The files the agent leaves stay in that sandbox; the conversation is not kept between calls.

## Roles and today's products

The runtime talks to roles, not products. Each role has exactly one adapter file that imports its product (the agent framework excepted: the runtime is built on it, so any layer may use it), so swapping a product means adding one module and changing one line in `api/dependencies.py`:

| Role | Today's product |
|---|---|
| **Sandbox service** — where the project's commands run | OpenSandbox |
| **Work graph** — the issues, dependencies, comments and claims the agents talk through | Beads: bd 1.4.0 in server mode against a Dolt SQL server sidecar in the runtime pod |
| **Agent framework** | PydanticAI + Pydantic AI Harness |

```mermaid
flowchart LR
    cp["Control plane"] -->|"forwards users"| rt["Project runtime<br/>api + agents"]
    subgraph pod["Runtime pod"]
        rt -->|"agent runs and commands via SandboxRunner"| obs["OpenSandboxRunner"]
        rt -.->|"bd, server mode (planned)"| dolt[("Dolt sidecar<br/>127.0.0.1<br/>runtime volume")]
    end
    rt -->|"model calls"| gw[(LLM gateway)]
    obs -->|"SDK and workspace backend"| sbs["Sandbox service"]
    sbs --> sbx["Sandbox<br/>/workspace: the agent's files<br/>sandbox image"]
    sbx -.->|"clone, push (planned)"| gh[(GitHub)]
```

```mermaid
classDiagram
    class SandboxRunner {
        <<interface>>
        +run(sandbox_id, command, timeout_seconds) RunResult
        +workspace(sandbox_id) SandboxWorkspace
    }
    class OpenSandboxRunner {
        +run(sandbox_id, command, timeout_seconds) RunResult
        +workspace(sandbox_id) SandboxWorkspace
    }
    SandboxRunner <|.. OpenSandboxRunner : implements
    api --> SandboxRunner : depends on
    agents --> SandboxRunner : depends on
    dependencies --> OpenSandboxRunner : creates
```

The runtime talks to sandboxes only through the `SandboxRunner` interface; `api/dependencies.py` is the
only place that picks the implementation, so moving off OpenSandbox means adding one module and
changing one line there.

## Layout

One process, one event loop. Layers, highest first — a layer never imports one above it (the import-linter contract enforces it); the folder and file names are the contract. See [apps/project_runtime/AGENTS.md](../../apps/project_runtime/AGENTS.md) for the folders and their rules. The pieces not built yet are marked planned.

## The Dolt sidecar and bd server mode (planned)

Several agents write to the work graph at the same time, and embedded Dolt allows one writer, so the runtime pod runs a Dolt SQL server sidecar beside the runtime. It listens on 127.0.0.1 only, and its data lives on the runtime volume. bd connects to it in server mode (`bd init --server --external`), with the password from the environment. Nothing deploys the sidecar yet; the runtime image already ships bd 1.4.0 with the checksum of the release it installs.

## The sandbox image (planned; the control plane still defaults to python:3.12-slim)

Agents' work runs in sandboxes built from the sandbox image: the OpenSandbox execd server plus the toolchain agents need — git, Python, uv, Node and pnpm, StrictDoc. The image carries no network policy of its own; network policy gives it internet access for package installs and blocks everything internal. Nothing builds or starts a sandbox from this image yet, and the sandbox-to-GitHub edge lands with it.

## Boundaries

- The runtime reaches only the LLM gateway and the sandbox service.
- Sandboxes have internet access but no readable secrets.
- The product repository never holds runtime state.
