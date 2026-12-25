# API

Two APIs, both designed and versioned by ASF:

- **Control plane API** (`/api/v1`): what users and the UI call. Projects, agents, admin.
- **Runtime API**: each project runtime's own endpoints: chat, the open questions, the board and the timeline for users, and halting and resuming the agents' work for the control plane. Users reach its public routes through the control plane at `/api/v1/projects/{project_id}/runtime/...`; the control plane forwards requests without interpreting them.

The live, detailed reference is the control plane's OpenAPI docs at `/docs` (Swagger) and `/redoc`.

## Control plane API

### Projects
| Method | Path | Does |
|---|---|---|
| `POST` | `/projects` | Create a project; it starts `creating` and becomes `active` once its resources are set up in the background |
| `GET` | `/projects` | List projects |
| `GET` | `/projects/{project_id}` | Get a project |
| `PATCH` | `/projects/{project_id}` | Update a project's settings |
| `POST` | `/projects/{project_id}/stop` | Stop development: remove sandboxes, halt agents; the runtime stays up |
| `POST` | `/projects/{project_id}/start` | Resume development |
| `DELETE` | `/projects/{project_id}` | Delete (soft): resources removed in the background, config kept, restorable |
| `POST` | `/projects/{project_id}/restore` | Restore a deleted project from its config and its GitHub repository |
| `GET` | `/projects/{project_id}/sandboxes` | The project's sandboxes as they are now |

### Agents
| Method | Path | Does |
|---|---|---|
| `GET` | `/agents` | List agent definitions |
| `GET` | `/agents/{agent_key}` | Get an agent definition |
| `POST` | `/projects/{project_id}/agents` | Add an agent to a project |
| `GET` | `/projects/{project_id}/agents` | List a project's agents |
| `GET` | `/projects/{project_id}/agents/{agent_id}` | Get a project's agent |
| `DELETE` | `/projects/{project_id}/agents/{agent_id}` | Remove an agent from a project |

### Admin
Admins see every provisioned resource, never project content.

| Method | Path | Does |
|---|---|---|
| `GET` | `/admin/projects` | All projects, including deleted |
| `GET` | `/admin/sandboxes` | All sandboxes across projects, as they are now |
| `DELETE` | `/admin/projects/{project_id}/sandboxes/{sandbox_name}` | Force-delete a stuck sandbox |

### Runtime proxy
| Method | Path | Does |
|---|---|---|
| any | `/projects/{project_id}/runtime/{path}` | Forwarded to the runtime's `/public/{path}`: only public routes are reachable. Responses stream back unbuffered (server-sent events included). Only content headers go each way, never credentials or cookies |

### Other
| Method | Path | Does |
|---|---|---|
| `GET` | `/healthz` | Health check: the process is running (unversioned) |
| `GET` | `/readyz` | Readiness check: the database answers (unversioned) |
| `POST` | `/ping-model` | Send a test prompt to a role's model |

## Runtime API

Public routes, which users reach through the proxy. Paths as the runtime serves them; through the proxy, drop `/public` (`/api/v1/projects/{project_id}/runtime/healthz`).

| Method | Path | Does |
|---|---|---|
| `GET` | `/public/healthz` | Health check: the runtime is serving requests |
| `GET` | `/public/agents` | The project's agents: their id, key, name, system prompt, tools and capabilities; an agent whose permission policy, tools, capabilities or skills the harness doesn't know is left out |
| `POST` | `/public/agents/{agent_id}/chat` | One chat turn with an agent that has the `chat` capability, over AG-UI: a `RunAgentInput` with one `user` message, or one `tool` message per question it answers, the run's AG-UI events back as server-sent events. The body must be JSON. The runtime keeps the history; tools the client sends are ignored. `parentRunId` must name the conversation's last run (omitted for a new one), else `409` and the client reloads; a `runId` the conversation already has is `409` too, a `parentRunId` for a conversation that doesn't exist `404`, and an empty message `422`. The user's response to a question is a `tool` message for its call, the response as JSON (or `error` to decline); each question tool's request and response formats are the component schemas marked `x-interaction`. A turn declines every open question it doesn't answer (a `user` message supersedes them); a response that doesn't fit the question gets `422` |
| `GET` | `/public/agents/{agent_id}/chat/{thread_id}` | The thread's saved history as JSON: `messages` in AG-UI's message format, each with an id that stays the same on every load, and `last_run_id`, the next turn's `parentRunId`; never runs the agent; `404` for a thread never saved |
| `GET` | `/public/tasks` | The board: every task the manager planned and hasn't deleted, in the order planned, each with its title, description, acceptance criteria, requirement ids, status (`to_do`, `in_progress`, `blocked`, `done`), its developer while it holds it, and why it is blocked; all `items` at once |
| `GET` | `/public/tasks/{task_id}` | One task, as the board lists it; `404` for a task not on the board |
| `GET` | `/public/events` | The timeline: every event the agents, the user and the work loop recorded, newest first and paged, each with its type, who recorded it, who acts on it, its task, its payload and when it was recorded; `400` for an invalid cursor |
| `GET` | `/public/questions` | The open questions the product manager keeps for the user, oldest first, each with what it decided for now (`provisional_answer`, `null` if nothing yet); all `items` at once |

### Control plane only

Outside `/public`, so the forward never reaches them.

| Method | Path | Does |
|---|---|---|
| `POST` | `/halt` | Halt the agents' work: the runs going are cancelled and run again from their start on resume; nothing new starts until then, across restarts too; chats go on |
| `POST` | `/resume` | Resume the agents' work after a halt |

Each runtime serves its own OpenAPI document, matching the project's harness version. It also publishes the Harness's `AskUserRequest` and `AskUserResponse` schemas, so clients get typed questions and answers.

## Conventions

- HTTP semantics per [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110); create returns `201` with `Location` and the created resource.
- Errors are [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457) problem details; they never include internals. Unless a gateway in front validates hosts, a disallowed `Host` header is rejected earlier, with a plain-text `400`.
- Request bodies with unknown fields are rejected with `422`, except AG-UI's, which ignore fields from newer clients.
- Everything under `/api/v1`, except `/healthz` and `/readyz`. Other paths outside `/api` serve the web UI from the same origin: its files, or its `index.html` for client-side routes.
- Lists use cursor pagination: `limit` and `cursor` in, `items` and `next_cursor` out (`null` on the last page). Fixed lists defined in code (`GET /agents`, the runtime's `/public/agents`) and the runtime's open questions and board return all `items` at once.
- Within `/api/v1`, changes are additive only, and enum values may be added; breaking changes go to a new version.
