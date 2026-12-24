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
        ProjectState state
        str state_reason
        int max_sandboxes
        int requirements_draft_timeout_minutes
        str harness_version
        datetime created_at
        datetime updated_at
    }

    class AgentDefinition {
        str key
        str name
        str description
        str system_prompt
        str permission_policy
        list~str~ tools
        map tool_overrides
        list~str~ capabilities
        list~str~ skills
    }

    class PermissionPolicy {
        str name
        str description
    }

    class ProjectAgent {
        uuid id
        str name
        str agent_key
        datetime created_at
    }

    class Runtime {
        str harness_version
        str status
    }

    class Sandbox {
        uuid project_id
        str name
        SandboxPhase phase
        datetime created_at
    }

    Project "1" *-- "1" Runtime : runs agents in
    Project "1" *-- "0..max_sandboxes" Sandbox : sandbox pool
    Project "1" *-- "*" ProjectAgent : agents
    AgentDefinition "1" <-- "*" ProjectAgent : instance of
    AgentDefinition "1" --> "1" PermissionPolicy : runs under
```

| Entity | Stored in | Description |
|---|---|---|
| **Project** | Control plane (Postgres) | A unit of work with its own namespace. `slug` names the namespace (`asf-<slug>`). |
| **AgentDefinition** | YAML files (control plane) | A kind of agent: its system prompt, the permission policy it runs under, its capabilities (`chat`, `code_read`, `code_write`), each bringing its own tools, and the single tools it may call besides, each with an optional new name or description, and the skills it may load (such as `verify-change`). One file per definition; the file name is its key. Published to the runtime with each agent of that kind. |
| **PermissionPolicy** | YAML file in the shared contracts package | What an agent may do in the repository. The file lists each policy by name with a one-line description; it ships with both the control plane and the harness. The runtime receives the policies with its agents and will enforce them; the control plane never does. |
| **ProjectAgent** | Control plane (Postgres) | An agent added to a project. Projects and agent definitions are many-to-many; each pairing is an instance with its own name, at most 20 per project. The control plane publishes a project's agents to its runtime. Deleted projects keep their agents, read-only. |
| **Runtime** | Kubernetes | The project's runtime pod, running the project's pinned harness version. |
| **Sandbox** | Sandbox service (OpenSandbox) | One of the project's sandboxes, tagged with its id. |

Conversations and agent memory belong to the project and live in the runtime's store, not in the control plane.

## Sandbox pool

Sandboxes come from the sandbox service (OpenSandbox), a standalone service outside ASF. While a project is active, the control plane's reconciler keeps exactly `max_sandboxes` of them there, tagged with the project's id; failed or stopped ones are replaced. The runtime finds its own by that tag and runs commands in them through the service's API. Which agent uses which sandbox is the runtime's choice and never reaches the control plane.

| Event | Sandboxes |
|---|---|
| Start, or the project becomes active | `max_sandboxes` sandboxes created |
| Change `max_sandboxes` | Sandboxes added or removed to match |
| Stop or delete | All deleted |

## Project lifecycle

A project has one `state`. Requests move it into an in-progress state and respond at once; the reconciler, a loop in the control plane, does the work and moves it on to the settled state. Actions are only accepted where the diagram has an arrow for them, so a project never receives a second request while one is in progress (delete is the exception: it is accepted at any time, and work for the earlier request is dropped).

```mermaid
stateDiagram-v2
    direction LR
    [*] --> creating : create
    creating --> active : resources set up
    active --> stopping : stop
    stopping --> stopped : work halted
    stopped --> starting : start
    starting --> active : resources set up
    creating --> deleting : delete
    active --> deleting : delete
    stopping --> deleting : delete
    stopped --> deleting : delete
    starting --> deleting : delete
    deleting --> deleted : everything removed
    deleted --> [*]
```

| State | Kind | Accepted actions | Runtime | Sandboxes | Data |
|---|---|---|---|---|---|
| **creating** | in progress → active | delete | being set up | being created | kept |
| **active** | settled | stop, delete | running | `max_sandboxes` running, agents working | kept |
| **stopping** | in progress → stopped | delete | running | being removed, agents halting | kept |
| **stopped** | settled | start, delete | running (history stays readable) | none | kept |
| **starting** | in progress → active | delete | running | being recreated | kept |
| **deleting** | in progress → deleted | none | being removed | being removed | being removed |
| **deleted** | settled | none (restore, later) | removed | removed | settings kept in the control plane; code in GitHub, once the git sync job exists; conversations removed |

Editing a project's settings, and adding or removing its agents, is accepted in any state but `deleting` and `deleted`, and doesn't change its state.

### How the reconciler moves a project

```mermaid
stateDiagram-v2
    direction LR
    [*] --> due : the state, its agents, max_sandboxes or the draft timeout changed, or a retry or recheck is due
    due --> attempted : on the next pass (transitions first, then a few rechecks)
    attempted --> settled : resources in line (the in-progress state moves on)
    attempted --> retrying : attempt failed, state_reason set
    attempted --> due : state changed meanwhile, result dropped
    attempted --> due : deletion still finishing
    retrying --> due : backoff passed (30 s, doubling, at most 5 min)
    settled --> due : recheck every 5 min (deleted too, removing leftovers)
```

- **One reconciler at a time.** Every replica runs the loop, but only the one holding a Postgres advisory lock reconciles; the others wait to take over. Attempts on a project therefore never overlap, even while a rollout runs two replicas.
- **The schedule lives in the reconciler's memory, not the database.** The project row holds only what users see (`state`, `state_reason`). After a restart every project is simply checked once.
- **Failures never end in a terminal state.** The project keeps its state, `state_reason` says what is wrong, and attempts continue with backoff, so a fix elsewhere heals it within minutes. A settled project whose recheck fails stays settled, with the reason as a warning.
- **Requests never wait:** no transaction stays open during an attempt. Its result is saved only if the state is still the one it started in.
- **Rechecks** of settled projects put back resources changed by hand.
