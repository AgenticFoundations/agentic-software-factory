# Domain model

## Entities

```mermaid
classDiagram
    direction LR

    class Project {
        uuid id
        str slug
        str name
        str description
        ProjectStatus status
        int max_sandboxes
        str harness_version
        datetime created_at
        datetime updated_at
    }

    class AgentDefinition {
        str key
        str name
        str description
        str system_prompt
        list~str~ tools
        list~str~ capabilities
    }

    class ProjectAgent {
        uuid id
        str name
        str agent_key
        str sandbox_name
        AgentStatus status
    }

    class Runtime {
        str harness_version
        str status
    }

    class Sandbox {
        uuid project_id
        str name
        SandboxPhase phase
        list~uuid~ agent_ids
        datetime created_at
    }

    Project "1" *-- "1" Runtime : runs agents in
    Project "1" *-- "0..max_sandboxes" Sandbox : sandbox pool
    Project "1" *-- "*" ProjectAgent : agents
    AgentDefinition "1" <-- "*" ProjectAgent : instance of
    ProjectAgent "*" --> "0..1" Sandbox : works in
```

| Entity | Stored in | Description |
|---|---|---|
| **Project** | Control plane (Postgres) | A unit of work with its own namespace. `slug` names the namespace (`asf-<slug>`). |
| **AgentDefinition** | Code | A kind of agent: system prompt, tools and capabilities (such as `chat`). |
| **ProjectAgent** | Control plane (Postgres) | An agent added to a project. Projects and agent definitions are many-to-many; each pairing is an instance with its own name and sandbox. |
| **Runtime** | Kubernetes | The project's runtime pod, running the project's pinned harness version. |
| **Sandbox** | Kubernetes | A sandbox pod in the project's pool. |

Conversations and agent memory belong to the project and live in the runtime's store, not in the control plane.

## Sandbox pool

Sandboxes are created on demand; `max_sandboxes` is a ceiling, not a size. A project always has `min(agents, max_sandboxes)` sandboxes.

| Event | Sandboxes |
|---|---|
| Add an agent | New sandbox if the pool is below the limit; otherwise the agent shares one, assigned round-robin |
| Remove an agent | Its sandbox is deleted if no agent is left in it |
| Stop | All deleted; agents keep no sandbox |
| Start | Recreated for the project's agents, up to the limit |
| Lower `max_sandboxes` | Extra sandboxes deleted; their agents move to the remaining ones |
| Raise `max_sandboxes` | Nothing until agents are added |

## Project lifecycle

```mermaid
stateDiagram-v2
    [*] --> active : create
    active --> stopped : stop
    stopped --> active : start
    active --> deleted : delete
    stopped --> deleted : delete
    deleted --> active : restore
```

A project's `status` is what the user asked for; its `sync_state` says whether its resources match yet (`pending`, `synced`, or `failed` with a reason, retried automatically).

| Status | Runtime | Sandboxes | Data |
|---|---|---|---|
| **active** | running | on demand, agents working | kept |
| **stopped** | running (history stays readable) | removed, agents halted | kept |
| **deleted** | removed | removed | config kept in the control plane, code in GitHub; conversations removed with the namespace |
