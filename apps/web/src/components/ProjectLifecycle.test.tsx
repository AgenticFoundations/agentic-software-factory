import { onlineManager } from "@tanstack/react-query";
import { createControlledPromise } from "@tanstack/react-router";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import type { Project, ProjectState } from "@/api/generated/controlPlane";
import { project, projectsUrl, spyOnAgents } from "@/test/fixtures";
import { openPath } from "@/test/openPath";
import { server } from "@/test/server";

const url = `${projectsUrl}/${project.id}`;
const path = `/projects/${project.id}`;
const reason = "The sandbox service is unavailable.";

function serve(current: Project): void {
  server.use(http.get(url, () => HttpResponse.json(current)));
  spyOnAgents();
}

async function submissionButton(
  user: UserEvent,
  name: string,
): Promise<HTMLElement> {
  const button = await screen.findByRole("button", { name });
  if (name === "Start project") return button;
  await user.click(button);
  const dialog = within(await screen.findByRole("dialog"));
  return dialog.getByRole("button", { name });
}

describe("project lifecycle", () => {
  it.each([
    ["creating", false, false, true],
    ["active", false, true, true],
    ["stopping", false, false, true],
    ["stopped", true, false, true],
    ["starting", false, false, true],
    ["deleting", false, false, false],
    ["deleted", false, false, false],
  ] as const)(
    "offers only valid actions while %s",
    async (state, start, stop, edit) => {
      serve({ ...project, state });
      openPath(`${path}/settings`);
      await screen.findByRole("heading", { name: "Details" });
      expect(
        screen.queryAllByRole("button", { name: "Start project" }),
      ).toHaveLength(Number(start));
      expect(
        screen.queryAllByRole("button", { name: "Stop project" }),
      ).toHaveLength(Number(stop));
      expect(
        screen.queryAllByRole("button", { name: "Delete project" }),
      ).toHaveLength(Number(edit));
      expect(screen.queryAllByRole("form")).toHaveLength(edit ? 2 : 0);
    },
  );

  it.each(["active", "stopped"] as const)(
    "keeps lifecycle actions off the %s project overview",
    async (state) => {
      serve({ ...project, state });
      openPath(path);
      await screen.findByRole("heading", { name: "Agents" });
      expect(
        screen.queryByRole("button", { name: /^(Start|Stop) project$/ }),
      ).not.toBeInTheDocument();
    },
  );

  it("asks for confirmation before stopping from the lifecycle section", async () => {
    serve(project);
    const user = userEvent.setup();
    openPath(path);
    await user.click(await screen.findByRole("tab", { name: "Settings" }));
    const lifecycle = within(
      await screen.findByRole("region", { name: "Project lifecycle" }),
    );
    expect(lifecycle.getByRole("status")).toHaveTextContent("Active");
    const danger = within(screen.getByRole("region", { name: "Danger zone" }));
    expect(danger.getAllByRole("button")).toHaveLength(1);
    expect(
      danger.getByRole("button", { name: "Delete project" }),
    ).toBeInTheDocument();
    await user.click(lifecycle.getByRole("button", { name: "Stop project" }));
    const dialog = within(
      await screen.findByRole("dialog", { name: `Stop ${project.name}?` }),
    );
    expect(
      dialog.getByText(/removes all sandboxes and their files/),
    ).toBeInTheDocument();
    await user.click(dialog.getByRole("button", { name: "Cancel" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(lifecycle.getByRole("status")).toHaveTextContent("Active");
  });

  it("shows an in-progress problem in the list and on the project", async () => {
    const failing = {
      ...project,
      state: "creating",
      state_reason: reason,
    } satisfies Project;
    serve(failing);
    server.use(
      http.get(projectsUrl, () =>
        HttpResponse.json({ items: [failing], next_cursor: null }),
      ),
    );
    const user = userEvent.setup();
    openPath("/projects");
    expect(await screen.findByRole("row", { name: /Atlas/ })).toHaveTextContent(
      reason,
    );
    await user.click(screen.getByRole("link", { name: project.name }));
    expect(await screen.findByRole("alert")).toHaveTextContent(reason);
    expect(
      screen.queryByRole("button", { name: "Retry" }),
    ).not.toBeInTheDocument();
  });

  it("clears a problem automatically even when the state stays active", async ({
    onTestFinished,
  }) => {
    vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] });
    onTestFinished(() => {
      vi.useRealTimers();
    });
    serve({ ...project, state_reason: reason });
    openPath(path);
    expect(await screen.findByRole("alert")).toHaveTextContent(reason);
    serve(project);
    await vi.advanceTimersByTimeAsync(30_000);
    await waitFor(() => {
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    });
    expect(screen.getByText("Active")).toBeInTheDocument();
  });

  it.each([
    ["active", "stop", "Stop project", "stopping", "Stopping"],
    ["stopped", "start", "Start project", "starting", "Starting"],
  ] as const)(
    "handles pending, failed and accepted %s transitions",
    async (state, endpoint, label, next, chip) => {
      const user = userEvent.setup();
      serve({ ...project, state });
      const pending = createControlledPromise<Response>();
      server.use(
        http.post(`${url}/${endpoint}`, () => pending, { once: true }),
        http.post(`${url}/${endpoint}`, () =>
          HttpResponse.json({ ...project, state: next }),
        ),
      );
      openPath(`${path}/settings`);
      const submit = await submissionButton(user, label);
      await user.click(submit);
      expect(submit).toBeDisabled();
      pending.resolve(
        HttpResponse.json({ detail: "Service unavailable." }, { status: 503 }),
      );
      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Service unavailable.",
      );
      await user.click(submit);
      const lifecycle = within(
        screen.getByRole("region", { name: "Project lifecycle" }),
      );
      expect(await lifecycle.findByText(chip)).toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: label }),
      ).not.toBeInTheDocument();
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    },
  );

  it("rejects an offline stop without replaying it on reconnect", async ({
    onTestFinished,
  }) => {
    serve(project);
    const stop = vi.fn(() =>
      HttpResponse.json({ ...project, state: "stopping" }),
    );
    server.use(http.post(`${url}/stop`, stop));
    const user = userEvent.setup();
    openPath(`${path}/settings`);
    const confirm = await submissionButton(user, "Stop project");
    onTestFinished(() => {
      onlineManager.setOnline(true);
    });
    onlineManager.setOnline(false);
    await user.click(confirm);
    expect(await screen.findByRole("alert")).toHaveTextContent(/offline/);
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    onlineManager.setOnline(true);
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(stop).not.toHaveBeenCalled();
  });

  it("waits for a pending settings save before stopping the same project", async () => {
    serve(project);
    const save = createControlledPromise<Response>();
    const stop = vi.fn(() =>
      HttpResponse.json({ ...project, state: "stopping" }),
    );
    server.use(
      http.patch(url, () => save),
      http.post(`${url}/stop`, stop),
    );
    const user = userEvent.setup();
    openPath(`${path}/settings`);
    const general = within(
      await screen.findByRole("form", { name: "General settings" }),
    );
    await user.clear(general.getByRole("textbox", { name: /Description/ }));
    await user.click(general.getByRole("button", { name: "Save" }));
    const confirm = await submissionButton(user, "Stop project");
    await user.click(confirm);
    expect(confirm).toBeDisabled();
    expect(stop).not.toHaveBeenCalled();
    save.resolve(HttpResponse.json({ ...project, description: "" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(stop).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("status")).toHaveTextContent("Stopping");
  });

  it.each([
    {
      scenario: "another client already started it",
      response: () =>
        HttpResponse.json(
          { detail: "Project is not stopped." },
          { status: 409 },
        ),
    },
    { scenario: "the response was lost", response: () => HttpResponse.error() },
    {
      scenario: "the gateway timed out",
      response: () => new HttpResponse(null, { status: 504 }),
    },
  ])(
    "refreshes the project after Start when $scenario",
    async ({ response }) => {
      let state: ProjectState = "stopped";
      server.use(
        http.get(url, () => HttpResponse.json({ ...project, state })),
        http.post(`${url}/start`, () => {
          state = "active";
          return response();
        }),
      );
      const user = userEvent.setup();
      openPath(`${path}/settings`);
      const lifecycle = within(
        await screen.findByRole("region", { name: "Project lifecycle" }),
      );
      await user.click(
        lifecycle.getByRole("button", { name: "Start project" }),
      );
      expect(await lifecycle.findByText("Active")).toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: "Start project" }),
      ).not.toBeInTheDocument();
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    },
  );
});
