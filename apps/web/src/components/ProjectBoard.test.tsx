import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import { RUNTIME_POLL_INTERVAL_MS } from "@/components/runtimePollInterval";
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

function failTasks(): void {
  server.use(
    http.get(`${runtimeUrl}/tasks`, () =>
      HttpResponse.json(
        { detail: "The project's runtime is unreachable." },
        { status: 503 },
      ),
    ),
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
    failTasks();
    openPath(path);
    expect(
      await screen.findByRole("button", { name: "Retry" }),
    ).toBeInTheDocument();
  });

  it("keeps the tasks it has when a refresh fails", async ({
    onTestFinished,
  }) => {
    vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] });
    onTestFinished(() => {
      vi.useRealTimers();
    });
    serveProject();
    serveTasks([task({ id: "a", title: "Book a court" })]);
    openPath(path);
    expect(await screen.findByText("Book a court")).toBeInTheDocument();
    failTasks();
    await vi.advanceTimersByTimeAsync(RUNTIME_POLL_INTERVAL_MS);
    expect(
      await screen.findByRole("button", { name: "Retry" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Book a court")).toBeInTheDocument();
  });
});
