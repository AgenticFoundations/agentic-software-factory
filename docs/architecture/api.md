# API

Two APIs, both designed and versioned by ASF:

- **Control plane API** (`/api/v1`): what users and the UI call. Projects, agents, admin.
- **Runtime API**: each project runtime's own endpoints (chat). Users reach it through the control plane at `/api/v1/projects/{project_id}/runtime/...`; the control plane forwards requests without interpreting them.

The live, detailed reference is the control plane's OpenAPI docs at `/docs` (Swagger) and `/redoc`.

## Control plane API

### Projects
| Method | Path | Does |
|---|---|---|
| `POST` | `/projects` | Create a project (namespace and runtime; sandboxes come on demand) |
| `GET` | `/projects` | List projects |
| `GET` | `/projects/{project_id}` | Get a project |
| `PATCH` | `/projects/{project_id}` | Update name, description or `max_sandboxes` |
| `POST` | `/projects/{project_id}/stop` | Stop development: remove sandboxes, halt agents; the runtime stays up |
| `POST` | `/projects/{project_id}/start` | Resume development |
| `DELETE` | `/projects/{project_id}` | Delete (soft): resources removed, config kept, restorable |
| `POST` | `/projects/{project_id}/restore` | Restore a deleted project from its config and its GitHub repository |
| `GET` | `/projects/{project_id}/sandboxes` | The project's sandboxes, live from Kubernetes, with the agents in each |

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
| `GET` | `/admin/sandboxes` | All sandboxes across projects, live from Kubernetes |
| `DELETE` | `/admin/projects/{project_id}/sandboxes/{sandbox_name}` | Force-delete a stuck sandbox |

### Runtime proxy
| Method | Path | Does |
|---|---|---|
| any | `/projects/{project_id}/runtime/{path}` | Forwarded to that project's runtime (public routes only), streaming included |

### Model proxy (runtimes only)
| Method | Path | Does |
|---|---|---|
| any | `/model/{path}` | OpenAI-compatible model access for runtimes; the control plane adds the gateway key. Each runtime authenticates as its project. |

### Other
| Method | Path | Does |
|---|---|---|
| `GET` | `/healthz` | Health check (unversioned) |
| `POST` | `/ping-model` | Send a test prompt to a role's model |

## Runtime API (through the proxy)

| Method | Path | Does |
|---|---|---|
| `POST` | `/public/agents/{agent_id}/chat` | Send a message; the reply streams back as server-sent events, with the agent's tool steps |
| `GET` | `/public/agents/{agent_id}/sessions/{session_id}` | A chat session's history |

Each runtime serves its own OpenAPI document, matching the project's harness version.

## Conventions

- Everything under `/api/v1`, except `/healthz`.
- Create returns `201` with the created resource and a `Location` header.
- Lists use cursor pagination. Query: `limit` and `cursor` (omit for the first page). Response: `{"items": [...], "next_cursor": "..."}`; pass `next_cursor` back as `cursor` for the next page; it is `null` on the last page. Cursors are opaque.
- Every error, validation included, is [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457) problem details (`application/problem+json`): `{"type": "about:blank", "title": "Conflict", "status": 409, "detail": "The slug is already taken."}`. Validation errors add an `errors` list. Errors never include internals. (A request with a disallowed `Host` header is rejected with a plain-text `400` before it reaches the API.)
- Enum values (such as a project's `status`) may be added over time; clients should handle values they don't know.
- Changes within `/api/v1` are additive only; breaking changes go to a new version.
