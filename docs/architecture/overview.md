# Architecture overview

ASF runs AI coding agents in isolated environments. Users create **projects**; each project gets its own **runtime** (where the agents think) and a pool of **sandboxes** (where commands run). A single **control plane** provisions all of it and is the only entry point for users.

## Components

```mermaid
flowchart LR
    user([User / UI / CLI])
    gateway[(LLM gateway)]
    github[(GitHub)]

    subgraph host["ASF host"]
        cp["Control plane<br/>FastAPI + web UI"]
        pg[("Postgres<br/>project config")]
    end

    subgraph cluster["Kubernetes cluster"]
        subgraph ns["Namespace per project: asf-&lt;slug&gt;"]
            rt["Runtime<br/>agent harness"]
            sb1["Sandbox 1"]
            sb2["Sandbox N"]
            store[("Project store<br/>conversations, history")]
            vol[("Workspace volume<br/>source code")]
            sync["Git sync job"]
        end
    end

    user -->|"/api/v1, web UI"| cp
    cp --- pg
    cp -->|"creates, stops, deletes"| ns
    cp -->|"forwards /runtime/*"| rt
    rt -->|"model calls"| gateway
    rt -->|"run commands (SWE-ReX)"| sb1
    rt -->|"run commands (SWE-ReX)"| sb2
    rt --- store
    sb1 --- vol
    sb2 --- vol
    sync --- vol
    sync -->|"push, clone"| github
```

| Component | Role | Owns |
|---|---|---|
| **Control plane** | Single backend and front door. Provisions projects on Kubernetes, forwards users to runtimes. | Project config, resources and their status, the model gateway key |
| **Runtime** | One per project. Runs the agent harness: agents, their tools and memory. Serves the project's own API (chat). Learns its agents from the `agents` ConfigMap the control plane writes, mounted as a directory so changes reach it without a restart. Calls the LLM gateway itself, with the gateway key from its namespace's `llm-gateway` Secret (for now one key shared by every project). | The project's content: conversations, history, working data |
| **Sandbox** | Where agents' commands run (tests, builds, file edits). Up to `max_sandboxes` per project. Each runs a small helper, [SWE-ReX](https://github.com/SWE-agent/SWE-ReX)'s server, that the runtime calls with SWE-ReX's client and a token it shares with its sandboxes. The image `ghcr.io/agenticfoundations/asf-sandbox:<harness_version>` is released with the runtime image, both from the same `swe-rex` version, so client and server always match. | Nothing; it works on the project's workspace volume |
| **Git sync job** | Short-lived job that pushes the workspace to GitHub (before delete) or clones it back (on restore). | The project's GitHub credential |
| **Postgres** | Control plane database. In development a disposable container; deployed, a persistent Postgres (in the cluster, or managed, such as Aurora). | Project config only |
| **LLM gateway** | OpenAI-compatible model endpoint (external). | |
| **GitHub** | Where project source code lives. | Source code |

**Provisioning follows the database.** API requests only record what users want (a project's `state`). A reconciler loop in the control plane brings each project's resources in line through the `Resources` interface, retries failures with exponential backoff (never giving up, so a fix elsewhere heals them), and rechecks settled projects so resources changed by hand are put back. A project's `state` shows the progress, and `state_reason` what is wrong if an attempt failed. Requests themselves never touch resources; the runtime forward only asks the separate, read-only `RuntimeAccess` interface where a project's runtime answers.

## Boundaries

- **The control plane never stores project content.** It owns config and resources; conversations and working data stay in the project.
- **The control plane never execs into sandboxes or reads project files.** It creates and deletes resources only.
- **The runtime reaches only its own project's sandboxes,** through their helper, never through Kubernetes: it holds no Kubernetes rights at all.
- **Sandboxes have no network and no secrets,** not even a Kubernetes service-account token. Only the runtime talks to them.
- **The git sync job treats the workspace as untrusted.** Sandboxes write to it, so the job runs git with hooks disabled and repository config ignored. It alone holds the GitHub credential and may reach only GitHub.
- **Users reach runtimes only through the control plane.** Runtimes are never exposed directly.

## Deployment: one namespace per project

```mermaid
flowchart TB
    subgraph ns["Namespace asf-&lt;slug&gt;"]
        direction TB
        policy["Pod Security: restricted<br/>Network: deny all by default<br/>Quota: max_sandboxes"]
        rt["Runtime pod<br/>no Kubernetes rights"]
        subgraph pool["Sandbox pool"]
            sb1["Sandbox"]
            sb2["Sandbox"]
        end
        vol[("Workspace volume")]
        sync["Git sync job<br/>GitHub credential"]
    end
    rt -->|"SWE-ReX"| pool
    pool --- vol
    sync --- vol
```

- **Pod Security `restricted`:** no root, no privileges, read-only root filesystem for sandboxes. Sandbox pods get no service-account token.
- **Network:** everything is denied unless allowed. Only the control plane may reach the runtime. The runtime may reach only DNS and the LLM gateway (its address range and port, set per installation, since network policies match addresses rather than names), and later its sandboxes' helpers. Two accepted risks: DNS lookups leave the cluster, so a compromised runtime could leak data through them, and the gateway's range may hold other hosts on the same port; the git sync job only GitHub; sandboxes nothing.
- **Runtime:** a Deployment with one replica and a Service, `runtime`, in the project namespace. It runs the image `ghcr.io/agenticfoundations/asf-runtime:<harness_version>`, the version recorded on the project at creation. It keeps running while the project is stopped and goes with the namespace on delete. Like the rest of the namespace, the reconciler applies it on every check, so projects created before it existed get it too, and the fields it sets are put back if changed by hand. A project becomes `active` only once its runtime is running; a runtime that can't start (missing image, crash loop) shows as the project's `state_reason` after three minutes.
- **Quota:** caps sandboxes at the project's `max_sandboxes`.
- **Workspace volume:** outlives pods, so recreating a sandbox loses no work.

Locally, the runtime on the host sends every project's commands to one sandbox that `make dev` runs in Docker, so a change to the sandbox never needs the cluster; unlike the cluster's, it can reach the network.

The cluster is [k3d](https://k3d.io/) (k3s in Docker). Local development (`make dev`) uses its own disposable cluster, `asf-dev`, rather than the deployed one, because local code runs there with admin rights.

## Delivery: continuous deployment with Argo CD

```mermaid
flowchart LR
    merge["Merge to main"] --> ci["CI: checks, arm64 image"]
    ci -->|push| ghcr[(GHCR)]
    ci -->|commit image tag| deploy["Deploy repo<br/>asf-deploy"]
    secrets[(GitHub Secrets)] -->|sealed, committed| deploy
    deploy -->|pulled by| argo
    subgraph cluster["Cluster, namespace asf-system"]
        argo["Argo CD"] --> pg[("Postgres")] --> migrate["Migration Job"] --> cp["Control plane"]
        gw["Traefik<br/>routes by host name"] --> cp
    end
    ghcr -->|pull| cp
    user([User]) -->|"Cloudflare Tunnel + Access<br/>asf.rohithkankipati.com"| gw
```

- **Two repositories:** this one builds the image; the deploy repo holds everything that runs in the cluster (cluster config, Argo CD, manifests). The image and its environment variables are the only contract between them.
- **Runtime images** come from harness releases: pushing a `harness/vX.Y.Z` tag makes CI publish `ghcr.io/agenticfoundations/asf-runtime:X.Y.Z` (public, so clusters pull it without a credential), only for a commit on `main` and only once per version. A tag rule lets only admins create release tags and nobody move or delete them, so a version's image never changes. In development, `make dev` runs the runtime on the host with hot reload instead.
- **Every sync** applies Postgres, runs the migration, then rolls out the control plane. A failed migration stops the sync and the running version keeps serving. Rollback is a revert of the tag commit; when that release's migration changed the schema in a way the older version can't read, run the migration's downgrade first. It refuses while a project is changing state: start no lifecycle actions during a rollback, and if a project can't settle, fix what its `state_reason` names first.
- **Front door:** Traefik routes requests by host name. Each app declares its host in an Ingress, and the control plane relies on the gateway to refuse unknown hosts (outside the cluster it checks them itself).
- **Control plane permissions:** its service account may only create, read, update and delete namespaces and apply what a project namespace holds. An admission policy confines it to namespaces named `asf-<slug>`, labelled `app.kubernetes.io/managed-by=asf` with Pod Security `restricted`, and owned by a project (`asf.dev/project-id`, which it can never change), so it can never reach `kube-system`, `asf-system` or other apps. Inside them it may only manage exactly what a project holds: the deny-all network policy, the policies letting the control plane reach the runtime and the runtime reach the gateway, the `llm-gateway` Secret with the runtime's gateway address and key, the `agents` ConfigMap listing the project's agents, and the runtime itself (its service account without a token, a cluster-internal Service, and a Deployment of the ASF runtime image). It has no exec or logs rights, and no secrets rights outside project namespaces; it can read back the `llm-gateway` Secrets it writes.
- **Postgres** runs under the CloudNativePG operator. Migrations run as the account that owns the tables; the control plane's account may only read and write data.
- **Secrets** live in GitHub Secrets and reach the cluster encrypted (Sealed Secrets); Kubernetes stores them encrypted at rest.

## Technology

| Area | Choice |
|---|---|
| Language and API | Python, FastAPI, Pydantic |
| Agents | PydanticAI |
| Control plane database | Postgres (SQLAlchemy, Alembic) |
| Project store | SQLite on the project's volume |
| Orchestration | Kubernetes (k3d locally), official Python client, behind the control plane's technology-neutral `Resources` interface |
| Web UI | React, TypeScript, Vite, MUI, Tailwind, TanStack Router and Query; a client generated from the control plane's OpenAPI with Orval; built files served by the control plane |
