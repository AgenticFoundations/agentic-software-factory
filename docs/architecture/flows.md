# Flows

## Create a project

Requests only record what the user wants, as the project's `state`, and respond at once; the reconciler, a loop in the control plane, brings the resources in line and retries any failure. Steps marked *(planned)* arrive with later work.

```mermaid
sequenceDiagram
    actor User
    participant CP as Control plane
    participant R as Reconciler
    participant DB as Postgres
    participant K8s as Kubernetes
    participant SBX as Sandbox service

    User->>CP: POST /projects {slug, name, max_sandboxes, requirements_draft_timeout_minutes}
    CP->>DB: insert project (creating)
    CP-->>User: 201 project (creating) + Location
    R->>DB: read projects due for an attempt
    R->>K8s: apply namespace asf-<slug> (security labels, deny-all network)
    R->>K8s: apply llm-gateway and sandbox-service Secrets, network policies (control plane in, gateway and sandbox service out)
    R->>K8s: apply ConfigMap runtime-config (the project's agents, permission policies and settings)
    R->>K8s: apply volume claim data (the runtime's data, kept until the project is deleted)
    R->>K8s: apply runtime (Deployment + Service), image asf-runtime:<harness_version>
    R->>SBX: create max_sandboxes sandboxes, tagged with the project
    R->>DB: state = active, or a state_reason (retried later)
```

## Add an agent to a project

```mermaid
sequenceDiagram
    actor User
    participant CP as Control plane
    participant DB as Postgres
    participant R as Reconciler
    participant K8s as Kubernetes
    participant RT as Runtime

    User->>CP: POST /projects/{id}/agents {agent_key}
    CP->>DB: insert project agent (409 if the project is deleted, the name taken or 20 agents reached)
    CP-->>User: 201 project agent + Location
    R->>DB: next pass: the project's agents changed
    R->>K8s: apply ConfigMap runtime-config: each agent with its definition (mounted into the runtime)
    Note over K8s,RT: the file updates in place within about a minute
    User->>CP: GET /projects/{id}/runtime/agents
    CP->>RT: forward to /public/agents
    RT-->>User: agents read from the file (via CP)
```

Removing an agent works the same way. The runtime never calls the control plane for its agents.

## Chat with an agent

The control plane forwards; the runtime does the work and keeps the conversation.

```mermaid
sequenceDiagram
    actor User
    participant CP as Control plane
    participant RT as Runtime
    participant SB as Sandbox
    participant LLM as LLM gateway

    User->>CP: POST /projects/{id}/runtime/agents/{agent_id}/chat (the new turn, parentRunId)
    CP->>RT: forward to /public/agents/{agent_id}/chat
    RT->>RT: load the conversation, check parentRunId is its last run
    loop until the agent answers or asks the user
        RT->>LLM: model call with the gateway key
        LLM-->>RT: next step
        RT->>SB: exec tool (read, write, run)
        SB-->>RT: result
        RT-->>User: stream the step (via CP)
    end
    RT->>RT: save the run
    RT-->>User: RUN_FINISHED (via CP)
```

## Reach a runtime

The forward is the same everywhere; only where the runtime answers differs. Deployed, each project's runtime is reached at its Service address in the cluster. In development (`ASF_RUNTIME_URL`), every project's requests go to the one runtime `make dev` runs on the host, which serves the agents and sandboxes of the project `ASF_DEV_PROJECT` names, following its agent changes in the cluster. The forward refuses projects being deleted or deleted, and otherwise forwards in any state: a runtime not up yet answers `503`.

```mermaid
sequenceDiagram
    actor User
    participant CP as Control plane
    participant RT as Runtime

    User->>CP: GET /projects/{id}/runtime/healthz
    CP->>CP: project exists and isn't deleted
    alt deployed
        CP->>RT: GET http://runtime.asf-<slug>.svc:8000/public/healthz
    else development
        CP->>RT: GET http://127.0.0.1:8001/public/healthz
    end
    RT-->>User: response, streamed back as it arrives (via CP)
```

## Stop and start

```mermaid
sequenceDiagram
    actor User
    participant CP as Control plane
    participant R as Reconciler
    participant DB as Postgres
    participant K8s as Kubernetes
    participant SBX as Sandbox service
    participant RT as Runtime

    User->>CP: POST /projects/{id}/stop (active only)
    CP->>DB: state = stopping
    CP-->>User: 200 project (stopping)
    R->>RT: POST /halt (planned)
    R->>SBX: remove the project's sandboxes
    R->>DB: state = stopped
    Note over RT: runtime keeps running,<br/>so chat history stays readable
    User->>CP: POST /projects/{id}/start (stopped only)
    CP->>DB: state = starting
    CP-->>User: 200 project (starting)
    R->>SBX: create max_sandboxes sandboxes, tagged with the project
    R->>RT: POST /resume (planned)
    R->>DB: state = active
```

## Delete and restore

```mermaid
sequenceDiagram
    actor User
    participant CP as Control plane
    participant R as Reconciler
    participant DB as Postgres
    participant K8s as Kubernetes
    participant SBX as Sandbox service
    participant GH as GitHub

    User->>CP: DELETE /projects/{id}
    CP->>DB: state = deleting (settings kept)
    CP-->>User: 200 project (deleting)
    R->>K8s: run git sync job: push latest work (planned)
    K8s->>GH: push (hooks disabled, repo config ignored)
    R->>SBX: remove the project's sandboxes (they live outside its namespace)
    R->>K8s: delete namespace
    loop until the namespace is gone
        R->>K8s: check again shortly
    end
    R->>DB: state = deleted
    User->>CP: POST /projects/{id}/restore (planned)
    CP->>DB: state = creating
    R->>K8s: create namespace and runtime
    R->>K8s: run git sync job: clone
    GH-->>K8s: source code into the workspace volume
    R->>DB: state = active
```
