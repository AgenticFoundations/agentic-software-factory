# Flows

## Create a project

```mermaid
sequenceDiagram
    actor User
    participant CP as Control plane
    participant DB as Postgres
    participant K8s as Kubernetes

    User->>CP: POST /projects {slug, name, max_sandboxes, agents}
    CP->>DB: insert project (active)
    CP->>K8s: create namespace asf-<slug><br/>(security, network, quota, runtime identity, volume)
    CP->>K8s: start runtime pod
    opt agents given
        CP->>CP: add each agent (below)
    end
    CP-->>User: 201 project + Location
```

## Add an agent to a project

```mermaid
sequenceDiagram
    actor User
    participant CP as Control plane
    participant DB as Postgres
    participant K8s as Kubernetes

    User->>CP: POST /projects/{id}/agents {agent_key}
    CP->>DB: insert project agent
    alt pool has fewer than max_sandboxes
        CP->>K8s: create sandbox pod
    end
    CP->>DB: assign agent to a sandbox (new one, or shared round-robin)
    CP-->>User: 201 project agent + Location
```

## Chat with an agent

The control plane forwards; the runtime does the work and keeps the conversation.

```mermaid
sequenceDiagram
    actor User
    participant CP as Control plane
    participant RT as Runtime
    participant SB as Sandbox
    participant LLM as LLM gateway

    User->>CP: POST /projects/{id}/runtime/public/agents/{agent_id}/chat
    CP->>RT: forward
    RT->>RT: load session, append user message
    loop until the agent answers
        RT->>CP: model call (model proxy)
        CP->>LLM: forward with gateway key
        LLM-->>CP: next step
        CP-->>RT: next step
        RT->>SB: exec tool (read, write, run)
        SB-->>RT: result
        RT-->>User: stream tool step (via CP)
    end
    RT->>RT: save reply
    RT-->>User: stream final reply (via CP)
```

## Stop and start

```mermaid
sequenceDiagram
    actor User
    participant CP as Control plane
    participant DB as Postgres
    participant K8s as Kubernetes

    participant RT as Runtime

    User->>CP: POST /projects/{id}/stop
    CP->>RT: halt agents
    CP->>K8s: delete sandbox pods
    CP->>DB: status = stopped
    Note over RT: runtime keeps running,<br/>so chat history stays readable
    User->>CP: POST /projects/{id}/start
    CP->>K8s: create sandbox pods for the agents, up to max_sandboxes
    CP->>DB: assign agents, status = active
```

## Delete and restore

```mermaid
sequenceDiagram
    actor User
    participant CP as Control plane
    participant DB as Postgres
    participant K8s as Kubernetes
    participant GH as GitHub

    User->>CP: DELETE /projects/{id}
    CP->>K8s: run git sync job: push latest work
    K8s->>GH: push (hooks disabled, repo config ignored)
    CP->>K8s: delete namespace
    CP->>DB: status = deleted (config kept)
    User->>CP: POST /projects/{id}/restore
    CP->>K8s: create namespace and runtime
    CP->>K8s: run git sync job: clone
    GH-->>K8s: source code into the workspace volume
    CP->>DB: status = active
```
