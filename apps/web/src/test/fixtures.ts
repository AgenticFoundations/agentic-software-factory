import { http, HttpResponse } from "msw";
import { type Mock, vi } from "vitest";

import type {
  AgentDefinition,
  Project,
  ProjectAgent,
} from "@/api/generated/controlPlane";
import type {
  ProjectEvent,
  ProjectAgent as RuntimeAgent,
  Task,
} from "@/api/generated/runtime";
import { server } from "@/test/server";

export const projectsUrl = "/api/v1/projects";
export const agentsUrl = "/api/v1/agents";

export const agentDefinition: AgentDefinition = {
  key: "greeting",
  name: "Greeting agent",
  description: "Greets you and answers briefly.",
  system_prompt: "You are the greeting agent of a software project.",
  permission_policy: "read_only",
  tools: [],
  capabilities: ["chat"],
};

export function projectAgent(
  overrides: Partial<ProjectAgent> = {},
): ProjectAgent {
  return {
    id: crypto.randomUUID(),
    project_id: project.id,
    agent_key: agentDefinition.key,
    name: "greeting-1",
    created_at: "2026-12-02T09:30:00Z",
    ...overrides,
  };
}

// The chat beside every project page asks the runtime which agents chat.
const noRuntimeAgents = http.get(
  `${projectsUrl}/:projectId/runtime/agents`,
  () => HttpResponse.json({ items: [] }),
);

// Opening a project overview fetches the project's agents, and its add
// dialog fetches the catalog; tests that open one stub both endpoints
// unless they exercise the agents data itself.
export function spyOnAgents(items: ProjectAgent[] = []): void {
  server.use(
    noRuntimeAgents,
    http.get(agentsUrl, () => HttpResponse.json({ items: [agentDefinition] })),
    http.get(`${projectsUrl}/:projectId/agents`, () =>
      HttpResponse.json({ items, next_cursor: null }),
    ),
  );
}

// Stubs the endpoints a project page touches: the project, the project list
// and the agent catalog. Callers add project-agents handlers via server.use
// when the tests exercise that data itself.
export function serveProject({
  current = project,
  list,
}: {
  readonly current?: Project;
  readonly list?: readonly Project[];
} = {}): void {
  let inList: readonly Project[];
  if (list === undefined) {
    inList = [current];
  } else if (list.some((item) => item.id === current.id)) {
    inList = list;
  } else {
    inList = [current, ...list];
  }
  server.use(
    http.get(`${projectsUrl}/:projectId`, ({ params }) => {
      const found = inList.find((item) => item.id === params["projectId"]);
      return found === undefined
        ? HttpResponse.json({ detail: "Project not found." }, { status: 404 })
        : HttpResponse.json(found);
    }),
    http.get(projectsUrl, () =>
      HttpResponse.json({ items: inList, next_cursor: null }),
    ),
    http.get(agentsUrl, () => HttpResponse.json({ items: [agentDefinition] })),
    http.get(`${projectsUrl}/:projectId/agents`, () =>
      HttpResponse.json({ items: [], next_cursor: null }),
    ),
    noRuntimeAgents,
  );
}

export const runtimeAgent: RuntimeAgent = {
  id: "5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f",
  agent_key: "greeting",
  name: "greeting-1",
  system_prompt: "You are the greeting agent of a software project.",
  tools: [],
  capabilities: ["chat"],
};

export const project: Project = {
  id: "5e694fc1-ecb5-4682-90ad-0efa94a94752",
  name: "Atlas",
  slug: "atlas",
  description: "Build an observatory",
  state: "active",
  state_reason: null,
  created_at: "2026-12-01T12:00:00Z",
  updated_at: "2026-12-01T12:00:00Z",
  max_sandboxes: 1,
  requirements_draft_timeout_minutes: 60,
  harness_version: "0.1.0",
};

export const otherProject: Project = {
  ...project,
  id: "309c6391-e4d6-4da6-b1ae-787fc54f126c",
  name: "Orion",
  slug: "orion",
};

export function spyOnProjectPatch(): Mock {
  const patch = vi.fn();
  server.use(
    http.patch(`${projectsUrl}/${project.id}`, () => {
      patch();
      return HttpResponse.json(project);
    }),
  );
  return patch;
}

export const runtimeUrl = `${projectsUrl}/${project.id}/runtime`;

export function task(overrides: Partial<Task> = {}): Task {
  return {
    id: "3f9a1c2e",
    title: "Book a court",
    description: "",
    acceptance_criteria: [],
    requirement_ids: [],
    status: "to_do",
    assignee: null,
    blocked_reason: null,
    ...overrides,
  };
}

export function projectEvent(
  overrides: Partial<ProjectEvent> = {},
): ProjectEvent {
  return {
    id: 1,
    type: "developer.task.ready_for_review",
    emitted_by: "developer-1",
    handler: "architect-1",
    task: null,
    payload: {},
    created_at: "2026-12-24T09:30:00Z",
    ...overrides,
  };
}

export function serveTasks(items: Task[]): void {
  server.use(
    http.get(`${runtimeUrl}/tasks`, () => HttpResponse.json({ items })),
  );
}
