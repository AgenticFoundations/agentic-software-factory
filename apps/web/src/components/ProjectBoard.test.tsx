import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import {
  project,
  runtimeUrl,
  serveProject,
  serveTasks,
  task,
} from "@/test/fixtures";
import { openPath } from "@/test/openPath";
import { server } from "@/test/server";

const path = `/projects/${project.id}/board`;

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
    openPath(path);
    const inProgress = within(
      await screen.findByRole("region", { name: "In progress" }),
    );
    expect(inProgress.getByText("Book a court")).toBeInTheDocument();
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

  it("says when nothing is planned yet", async () => {
    serveProject();
    serveTasks([]);
    openPath(path);
    expect(
      await screen.findByRole("heading", { name: "No tasks yet" }),
    ).toBeInTheDocument();
  });

  it("offers a retry when the runtime can't answer", async () => {
    serveProject();
    server.use(
      http.get(`${runtimeUrl}/tasks`, () =>
        HttpResponse.json(
          { detail: "The project's runtime is unreachable." },
          { status: 503 },
        ),
      ),
    );
    openPath(path);
    expect(
      await screen.findByRole("button", { name: "Retry" }),
    ).toBeInTheDocument();
  });
});
