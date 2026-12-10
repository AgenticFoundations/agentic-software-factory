import { http, HttpResponse } from "msw";
import { type Mock, vi } from "vitest";

import type { Project } from "@/api/generated/controlPlane";
import { server } from "@/test/server";

export const projectsUrl = "/api/v1/projects";

export const project: Project = {
  id: "5e694fc1-ecb5-4682-90ad-0efa94a94752",
  name: "Atlas",
  slug: "atlas",
  description: "Build an observatory",
  status: "active",
  sync_state: "synced",
  sync_error: null,
  created_at: "2026-12-01T12:00:00Z",
  updated_at: "2026-12-01T12:00:00Z",
  max_sandboxes: 1,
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
