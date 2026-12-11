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
```

| Entity | Stored in | Description |
|---|---|---|
| **Project** | Control plane (Postgres) | A unit of work with its own namespace. `slug` names the namespace (`asf-<slug>`). |
| **AgentDefinition** | Code (control plane) | A kind of agent: system prompt, tools and capabilities (such as `chat`). Published to the runtime with each agent of that kind. |
| **ProjectAgent** | Control plane (Postgres) | An agent added to a project. Projects and agent definitions are many-to-many; each pairing is an instance with its own name. The control plane publishes a project's agents to its runtime. Deleted projects keep their agents, read-only. |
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
| **creating** | in progress → active | delete | being set up | none | kept |
| **active** | settled | stop, delete | running | on demand, agents working | kept |
| **stopping** | in progress → stopped | delete | running | being removed, agents halting | kept |
| **stopped** | settled | start, delete | running (history stays readable) | none | kept |
| **starting** | in progress → active | delete | running | being recreated | kept |
| **deleting** | in progress → deleted | none | being removed | being removed | being removed |
| **deleted** | settled | none (restore, later) | removed | removed | settings kept in the control plane; code in GitHub, once the git sync job exists; conversations removed |

Editing a project's settings is accepted in any state but `deleting` and `deleted`, and doesn't change its state.

### How the reconciler moves a project

```mermaid
stateDiagram-v2
    direction LR
    [*] --> due : the state changed, or a retry or recheck is due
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
