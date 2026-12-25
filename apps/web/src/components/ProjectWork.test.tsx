import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import type { ProjectEvent, Task } from "@/api/generated/runtime";
import { project, projectsUrl, serveProject } from "@/test/fixtures";
import { openPath } from "@/test/openPath";
import { server } from "@/test/server";

const runtimeUrl = `${projectsUrl}/${project.id}/runtime`;

function task(overrides: Partial<Task>): Task {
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

function event(
  id: number,
  overrides: Partial<ProjectEvent> = {},
): ProjectEvent {
  return {
    id,
    type: "manager.task.created",
    emitted_by: "manager-1",
    handler: null,
    task: null,
    payload: {},
    created_at: "2026-12-24T09:30:00Z",
    ...overrides,
  };
}

function serveTasks(items: Task[]): void {
  server.use(
    http.get(`${runtimeUrl}/tasks`, () => HttpResponse.json({ items })),
  );
}

describe("project board", () => {
  it("shows each task in the column of its state", async () => {
    serveProject();
    serveTasks([
      task({
        id: "a",
        title: "Book a court",
        status: "in_progress",
        assignee: "developer-1",
      }),
      task({
        id: "b",
        title: "Pay",
        status: "blocked",
        blocked_reason: "No API key.",
      }),
      task({ id: "c", title: "Sign in", status: "done" }),
    ]);
    openPath(`/projects/${project.id}/board`);
    const inProgress = within(
      await screen.findByRole("region", { name: "In progress" }),
    );
    expect(await inProgress.findByText("Book a court")).toBeInTheDocument();
    expect(inProgress.getByText("developer-1")).toBeInTheDocument();
    const blocked = within(screen.getByRole("region", { name: "Blocked" }));
    expect(blocked.getByText("No API key.")).toBeInTheDocument();
    expect(
      within(screen.getByRole("region", { name: "Done" })).getByText("Sign in"),
    ).toBeInTheDocument();
    expect(
      within(screen.getByRole("region", { name: "To do" })).getByText(
        "No tasks",
      ),
    ).toBeInTheDocument();
  });

  it("offers a retry when the runtime can't answer", async () => {
    serveProject();
    server.use(
      http.get(`${runtimeUrl}/tasks`, () =>
        HttpResponse.json(
          { detail: "The project's runtime isn't running." },
          { status: 503 },
        ),
      ),
    );
    openPath(`/projects/${project.id}/board`);
    expect(
      await screen.findByRole("button", { name: "Retry" }),
    ).toBeInTheDocument();
  });
});

const firstPage = {
  items: [
    event(3, {
      type: "any.escalation.raised",
      emitted_by: "developer-1",
      handler: "architect-1",
      task: "3f9a1c2e",
      payload: { to: "architect", question: "Which database?" },
    }),
    event(2, {
      type: "pm.requirements.finalized",
      emitted_by: "supervisor",
      handler: "architect-1",
      payload: { reason: "timeout" },
    }),
  ],
  next_cursor: "older",
};
const olderPage = { items: [event(1)], next_cursor: null };

describe("project timeline", () => {
  it("says what happened in plain words, with its task, and loads older events", async () => {
    serveProject();
    serveTasks([task({})]);
    server.use(
      http.get(`${runtimeUrl}/events`, ({ request }) =>
        HttpResponse.json(
          new URL(request.url).searchParams.get("cursor") === "older"
            ? olderPage
            : firstPage,
        ),
      ),
    );
    const user = userEvent.setup();
    openPath(`/projects/${project.id}/timeline`);
    const table = within(
      await screen.findByRole("table", { name: "Timeline, newest first" }),
    );
    expect(
      table.getByText("developer-1 → architect-1: Escalation raised"),
    ).toBeInTheDocument();
    expect(table.getByText("Which database?")).toBeInTheDocument();
    expect(table.getByText("Task: Book a court")).toBeInTheDocument();
    expect(
      table.getByText("Requirements finalized (timeout)"),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Load older events" }));
    expect(
      await table.findByText("manager-1: Task created"),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Load older events" }),
    ).not.toBeInTheDocument();
  });

  it("says when nothing has happened yet", async () => {
    serveProject();
    serveTasks([]);
    server.use(
      http.get(`${runtimeUrl}/events`, () =>
        HttpResponse.json({ items: [], next_cursor: null }),
      ),
    );
    openPath(`/projects/${project.id}/timeline`);
    expect(
      await screen.findByRole("heading", { name: "Nothing has happened yet" }),
    ).toBeInTheDocument();
  });
});
