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
        str sandbox
        AgentStatus status
    }

    class Runtime {
        str harness_version
        str status
    }

    class Sandbox {
        str name
        str phase
        list agents
    }

    Project "1" *-- "1" Runtime : runs agents in
    Project "1" *-- "0..max_sandboxes" Sandbox : sandbox pool
    Project "1" *-- "*" ProjectAgent : agents
    AgentDefinition "1" <-- "*" ProjectAgent : instance of
    ProjectAgent "*" --> "1" Sandbox : works in
```

| Entity | Stored in | Description |
|---|---|---|
| **Project** | Control plane (Postgres) | A unit of work with its own namespace. `slug` names the namespace (`asf-<slug>`). |
| **AgentDefinition** | Code | A kind of agent: system prompt, tools and capabilities (`chat` first). Defined in code for now. |
| **ProjectAgent** | Control plane (Postgres) | An agent added to a project. Projects and agent definitions are many-to-many; each pairing is an instance with its own name and sandbox. |
| **Runtime** | Kubernetes | The project's runtime pod, running the project's pinned harness version. |
| **Sandbox** | Kubernetes | A sandbox pod in the project's pool. Agents are assigned to sandboxes round-robin, so agents may share one. |

Conversations and agent memory belong to the project and live in the runtime's store, not in the control plane.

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

| Status | Runtime | Sandboxes | Data |
|---|---|---|---|
| **active** | running | running, agents working | kept |
| **stopped** | running (history stays readable) | removed, agents halted | kept |
| **deleted** | removed | removed | config kept in the control plane; code in GitHub; restorable |
