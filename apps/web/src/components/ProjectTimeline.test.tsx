import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import {
  project,
  projectEvent,
  runtimeUrl,
  serveProject,
  serveTasks,
  task,
} from "@/test/fixtures";
import { openPath } from "@/test/openPath";
import { server } from "@/test/server";

const path = `/projects/${project.id}/timeline`;

const firstPage = {
  items: [
    projectEvent({
      id: 3,
      type: "any.escalation.raised",
      task: "3f9a1c2e",
      payload: { to: "architect", question: "Which database?" },
    }),
    projectEvent({
      id: 2,
      type: "pm.requirements.finalized",
      emitted_by: "supervisor",
      payload: { reason: "Nobody confirmed it in time." },
    }),
  ],
  next_cursor: "older",
};
const olderPage = {
  items: [
    projectEvent({
      type: "manager.task.created",
      emitted_by: "manager-1",
      handler: null,
      task: "gone0000",
    }),
  ],
  next_cursor: null,
};

describe("project timeline", () => {
  it("says what happened in plain words, with its task, and loads older events", async () => {
    serveProject();
    serveTasks([task()]);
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
    openPath(path);
    const table = within(
      await screen.findByRole("table", { name: "Timeline, newest first" }),
    );
    expect(
      table.getByText("developer-1 → architect-1: Escalation raised"),
    ).toBeInTheDocument();
    expect(table.getByText("Which database?")).toBeInTheDocument();
    expect(await table.findByText("Task: Book a court")).toBeInTheDocument();
    expect(table.getByText("Requirements finalized")).toBeInTheDocument();
    expect(table.getByText("Nobody confirmed it in time.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Load older events" }));
    expect(
      await table.findByText("manager-1: Task created"),
    ).toBeInTheDocument();
    expect(table.queryByText(/gone0000/u)).not.toBeInTheDocument();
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
    openPath(path);
    expect(
      await screen.findByRole("heading", { name: "Nothing has happened yet" }),
    ).toBeInTheDocument();
  });
});
