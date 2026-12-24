import { onlineManager } from "@tanstack/react-query";
import type { queries, BoundFunctions } from "@testing-library/react";
import { screen, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi, type Mock } from "vitest";

import type { Project } from "@/api/generated/controlPlane";
import {
  project,
  projectsUrl,
  serveProject,
  spyOnAgents,
  spyOnProjectPatch,
} from "@/test/fixtures";
import { openPath } from "@/test/openPath";
import { server } from "@/test/server";
import { openGeneralSettings } from "@/test/settings";
import { stubViewport } from "@/test/viewport";

async function fillCreateForm(
  user: UserEvent,
  slug: string,
  sandboxes?: string,
): Promise<void> {
  await user.type(
    screen.getByRole("textbox", { name: /Project name/ }),
    "Atlas",
  );
  await user.type(screen.getByRole("textbox", { name: /Project slug/ }), slug);
  if (sandboxes === undefined) return;
  const limit = screen.getByRole("spinbutton", { name: /Sandbox limit/ });
  await user.clear(limit);
  await user.type(limit, sandboxes);
}

async function openCreateDialog(): Promise<{
  user: UserEvent;
  post: Mock;
  dialog: BoundFunctions<typeof queries>;
}> {
  const user = userEvent.setup();
  const post = vi.fn();
  server.use(
    http.get(projectsUrl, () =>
      HttpResponse.json({ items: [], next_cursor: null }),
    ),
    http.post(projectsUrl, () => {
      post();
      return HttpResponse.json(project, { status: 201 });
    }),
  );
  openPath("/projects");
  await user.click(await screen.findByRole("button", { name: "New project" }));
  const dialog = within(screen.getByRole("dialog", { name: "New project" }));
  return { user, post, dialog };
}

async function openDeleteDialog(user: UserEvent): Promise<{
  dialog: BoundFunctions<typeof queries>;
  slug: HTMLElement;
  confirm: HTMLElement;
}> {
  await user.click(
    await screen.findByRole("button", { name: "Delete project" }),
  );
  const dialog = within(
    screen.getByRole("dialog", { name: `Delete ${project.name}?` }),
  );
  return {
    dialog,
    slug: dialog.getByRole("textbox", { name: /to confirm/ }),
    confirm: dialog.getByRole("button", { name: "Delete project" }),
  };
}

describe("project navigation", () => {
  it("keeps loaded projects when the next page fails and resumes from the cursor", async () => {
    const user = userEvent.setup();
    const older = {
      ...project,
      id: "309c6391-e4d6-4da6-b1ae-787fc54f126c",
      name: "Orion",
      slug: "orion",
      state: "stopped",
    };
    let shouldFailNextPage = true;
    server.use(
      http.get(projectsUrl, ({ request }) => {
        const cursor = new URL(request.url).searchParams.get("cursor");
        if (cursor === null)
          return HttpResponse.json({ items: [project], next_cursor: "older" });
        if (cursor !== "older") return new HttpResponse(null, { status: 400 });
        if (shouldFailNextPage) return new HttpResponse(null, { status: 503 });
        return HttpResponse.json({ items: [older], next_cursor: null });
      }),
    );
    openPath("/projects");
    await user.click(
      await screen.findByRole("button", { name: "Load more projects" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("503");
    const directory = within(
      screen.getByRole("table", { name: "Projects, newest first" }),
    );
    expect(
      directory.getByRole("columnheader", { name: "Status" }),
    ).toBeInTheDocument();
    const row = within(directory.getByRole("row", { name: /Atlas/ }));
    expect(row.getByRole("link", { name: project.name })).toBeInTheDocument();
    expect(row.getByText("Active")).toBeInTheDocument();
    shouldFailNextPage = false;
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByRole("link", { name: older.name }),
    ).toBeInTheDocument();
    expect(screen.getByText("Stopped")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Load more projects" }),
    ).not.toBeInTheDocument();
  });

  it("creates a project, refreshes the list, and opens it by ID", async () => {
    stubViewport(false);
    const user = userEvent.setup();
    const items: Project[] = [];
    let submitted: unknown;
    server.use(
      http.get(projectsUrl, () =>
        HttpResponse.json({ items, next_cursor: null }),
      ),
      http.post(projectsUrl, async ({ request }) => {
        submitted = await request.json();
        items.push(project);
        return HttpResponse.json(project, { status: 201 });
      }),
      http.get(`${projectsUrl}/${project.id}`, () =>
        HttpResponse.json(project),
      ),
    );
    spyOnAgents();
    const router = openPath("/projects");
    expect(await screen.findByText("No projects yet")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "New project" }));
    await user.type(
      screen.getByRole("textbox", { name: /Project name/ }),
      project.name,
    );
    await user.type(
      screen.getByRole("textbox", { name: /Project slug/ }),
      project.slug,
    );
    await user.type(
      screen.getByRole("textbox", { name: "Description" }),
      project.description,
    );
    await user.click(screen.getByRole("button", { name: "Create project" }));
    const banner = screen.getByRole("banner");
    const link = await screen.findByRole("link", { name: project.name });
    expect(submitted).toStrictEqual({
      name: project.name,
      slug: project.slug,
      description: project.description,
      max_sandboxes: 1,
      requirements_draft_timeout_minutes: 60,
    });
    await user.click(link);
    expect(
      await screen.findByRole("heading", { level: 1, name: project.name }),
    ).toBeInTheDocument();
    expect(router.state.location.pathname).toBe(`/projects/${project.id}`);
    expect(screen.getByRole("banner")).toBe(banner);
    expect(screen.getByRole("tab", { name: "Overview" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(
      await screen.findByRole("heading", { name: "Agents" }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Settings" }));
    expect(
      await screen.findByRole("heading", { name: "General" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("banner")).toBe(banner);
    await user.click(screen.getByRole("button", { name: "Chat" }));
    const chat = within(
      await screen.findByRole("complementary", { name: "Agent chat" }),
    );
    expect(await chat.findByText("No agent here chats")).toBeInTheDocument();
    await user.click(chat.getByRole("button", { name: "Hide chat" }));
    await user.click(await screen.findByRole("button", { name: "Open menu" }));
    const menu = within(
      await screen.findByRole("navigation", { name: "Main" }),
    );
    await user.click(menu.getByRole("link", { name: "Projects" }));
    expect(
      await screen.findByRole("heading", { level: 1, name: "Projects" }),
    ).toBeInTheDocument();
  });

  it("docks the chat on wide screens, collapses the sidebar and switches projects", async () => {
    stubViewport();
    spyOnAgents();
    server.use(
      http.get(`${projectsUrl}/${project.id}`, () =>
        HttpResponse.json(project),
      ),
      http.get(projectsUrl, () =>
        HttpResponse.json({ items: [project], next_cursor: null }),
      ),
    );
    const user = userEvent.setup();
    const router = openPath(`/projects/${project.id}/settings`);
    expect(
      await screen.findByRole("tab", { name: "Settings" }),
    ).toHaveAttribute("aria-selected", "true");
    const main = within(screen.getByRole("navigation", { name: "Main" }));
    expect(main.getByRole("link", { name: "Projects" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    const chat = screen.getByRole("complementary", { name: "Agent chat" });
    expect(
      screen.queryByRole("button", { name: "Chat" }),
    ).not.toBeInTheDocument();
    await user.click(within(chat).getByRole("button", { name: "Hide chat" }));
    expect(chat).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Chat" }));
    expect(
      screen.getByRole("complementary", { name: "Agent chat" }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Collapse sidebar" }));
    expect(
      screen.getByRole("button", { name: "Expand sidebar" }),
    ).toHaveAttribute("aria-expanded", "false");
    const breadcrumb = within(
      screen.getByRole("navigation", { name: "Breadcrumb" }),
    );
    await user.click(breadcrumb.getByRole("button", { name: project.name }));
    const switcher = within(
      await screen.findByRole("menu", { name: "Switch project" }),
    );
    expect(
      await switcher.findByRole("menuitem", { name: project.name }),
    ).toHaveClass("Mui-selected");
    await user.click(switcher.getByRole("menuitem", { name: "All projects" }));
    expect(
      await screen.findByRole("heading", { level: 1, name: "Projects" }),
    ).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/projects");
  });

  it("saves each section inline, retrying with the draft intact", async () => {
    stubViewport(false);
    const url = `${projectsUrl}/${project.id}`;
    const payloads: unknown[] = [];
    let current = project;
    server.use(
      http.get(url, () => HttpResponse.json(current)),
      http.get(projectsUrl, () =>
        HttpResponse.json({ items: [current], next_cursor: null }),
      ),
      http.patch(url, async ({ request }) => {
        const changes = (await request.json()) as Partial<Project>;
        payloads.push(changes);
        if (payloads.length === 1)
          return HttpResponse.json(
            { detail: "Could not save project." },
            { status: 503 },
          );
        current = { ...current, ...changes };
        return HttpResponse.json(current);
      }),
    );
    const user = userEvent.setup();
    const general = within(await openGeneralSettings());
    const resources = within(
      screen.getByRole("form", { name: "Resource settings" }),
    );
    const save = general.getByRole("button", { name: "Save" });
    expect(save).toBeDisabled();
    const name = general.getByRole("textbox", { name: /Project name/ });
    await user.type(name, " Observatory  ");
    await user.clear(general.getByRole("textbox", { name: /Description/ }));
    expect(general.getByText("Unsaved changes")).toBeInTheDocument();
    expect(resources.getByRole("button", { name: "Save" })).toBeDisabled();
    await user.click(save);
    expect(await general.findByRole("alert")).toHaveTextContent(
      "Could not save project.",
    );
    expect(name).toHaveValue("Atlas Observatory  ");
    await user.click(save);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Atlas Observatory",
      }),
    ).toBeInTheDocument();
    expect(general.getByText("Saved")).toBeInTheDocument();
    expect(general.getByRole("textbox", { name: /Project name/ })).toHaveValue(
      "Atlas Observatory",
    );
    expect(
      screen.getByRole("navigation", { name: "Breadcrumb" }),
    ).toHaveTextContent("Atlas Observatory");
    const limit = resources.getByRole("spinbutton", { name: /Sandbox limit/ });
    await user.clear(limit);
    await user.type(limit, "4");
    await user.click(resources.getByRole("button", { name: "Save" }));
    expect(await resources.findByText("Saved")).toBeInTheDocument();
    const changes = { name: "Atlas Observatory", description: "" };
    expect(payloads).toStrictEqual([changes, changes, { max_sandboxes: 4 }]);
    await user.click(screen.getByRole("link", { name: "Projects" }));
    expect(
      await screen.findByRole("link", { name: "Atlas Observatory" }),
    ).toBeInTheDocument();
  });

  it("saves only the draft timeout and explains an out-of-range one", async () => {
    const payloads: unknown[] = [];
    server.use(
      http.patch(`${projectsUrl}/${project.id}`, async ({ request }) => {
        const changes = (await request.json()) as Partial<Project>;
        payloads.push(changes);
        return HttpResponse.json({ ...project, ...changes });
      }),
    );
    serveProject();
    const user = userEvent.setup();
    await openGeneralSettings();
    const requirements = within(
      screen.getByRole("form", { name: "Requirements settings" }),
    );
    const timeout = requirements.getByRole("spinbutton", {
      name: /Draft timeout/,
    });
    expect(timeout).toHaveValue(60);
    await user.clear(timeout);
    await user.type(timeout, "2");
    await user.click(requirements.getByRole("button", { name: "Save" }));
    expect(
      await requirements.findByText("Use 5 to 1440 minutes."),
    ).toBeInTheDocument();
    await user.type(timeout, "0");
    await user.click(requirements.getByRole("button", { name: "Save" }));
    expect(await requirements.findByText("Saved")).toBeInTheDocument();
    expect(payloads).toStrictEqual([
      { requirements_draft_timeout_minutes: 20 },
    ]);
  });

  it("discards drafts without saving and copies identifiers", async () => {
    const url = `${projectsUrl}/${project.id}`;
    const patch = spyOnProjectPatch();
    server.use(http.get(url, () => HttpResponse.json(project)));
    const user = userEvent.setup();
    const general = within(await openGeneralSettings());
    const name = general.getByRole("textbox", { name: /Project name/ });
    await user.type(name, " draft");
    await user.click(general.getByRole("button", { name: "Discard" }));
    expect(name).toHaveValue(project.name);
    expect(general.getByRole("button", { name: "Save" })).toBeDisabled();
    expect(general.queryByText("Unsaved changes")).not.toBeInTheDocument();
    expect(patch).not.toHaveBeenCalled();
    expect(screen.getByText("v0.1.0")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Copy project ID" }));
    expect(await navigator.clipboard.readText()).toBe(project.id);
    expect(await screen.findByRole("tooltip")).toHaveTextContent("Copied");
  });

  it("deletes a project only after its slug is typed, then returns to the list", async () => {
    const url = `${projectsUrl}/${project.id}`;
    let current: Project = project;
    let attempts = 0;
    server.use(
      http.get(url, () => HttpResponse.json(current)),
      http.get(projectsUrl, () =>
        HttpResponse.json({
          items: current.state === "deleted" ? [] : [current],
          next_cursor: null,
        }),
      ),
      http.delete(url, () => {
        attempts += 1;
        if (attempts === 1)
          return HttpResponse.json(
            { detail: "Not implemented yet." },
            { status: 501 },
          );
        current = { ...project, state: "deleted" };
        return HttpResponse.json(current);
      }),
    );
    const user = userEvent.setup();
    const router = openPath(`/projects/${project.id}/settings`);
    const { dialog, slug, confirm } = await openDeleteDialog(user);
    expect(
      dialog.getByText(/permanently removes project data/),
    ).toBeInTheDocument();
    expect(confirm).toBeDisabled();
    await user.type(slug, "atla");
    expect(confirm).toBeDisabled();
    await user.type(slug, "s");
    await user.click(confirm);
    expect(await dialog.findByRole("alert")).toHaveTextContent(
      "Not implemented yet.",
    );
    await user.click(confirm);
    expect(await screen.findByText("No projects yet")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/projects");
    expect(attempts).toBe(2);
  });

  it("does not delete on Enter while the slug is unconfirmed", async () => {
    const url = `${projectsUrl}/${project.id}`;
    const remove = vi.fn();
    server.use(
      http.get(url, () => HttpResponse.json(project)),
      http.get(projectsUrl, () =>
        HttpResponse.json({ items: [project], next_cursor: null }),
      ),
      http.delete(url, remove),
    );
    const user = userEvent.setup();
    openPath(`/projects/${project.id}/settings`);
    const { slug } = await openDeleteDialog(user);
    await user.type(slug, "atla");
    // Enter submits the form; a wrong slug must not reach the API.
    await user.keyboard("{Enter}");
    expect(remove).not.toHaveBeenCalled();
  });

  it("keeps the projects link available when a bookmarked project is missing", async () => {
    stubViewport(false);
    server.use(
      http.get(`${projectsUrl}/${project.id}`, () =>
        HttpResponse.json({ detail: "Project not found." }, { status: 404 }),
      ),
    );
    openPath(`/projects/${project.id}`);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Couldn't load project",
      }),
    ).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Project not found.",
    );
    expect(screen.getByRole("link", { name: "Projects" })).toHaveAttribute(
      "href",
      "/projects",
    );
  });

  it("explains invalid values in the create dialog without sending them", async () => {
    const { user, post, dialog } = await openCreateDialog();
    await fillCreateForm(user, "Bad Slug", "11");
    await user.click(dialog.getByRole("button", { name: "Create project" }));
    expect(
      await dialog.findByText(
        "Use lowercase letters, numbers and internal hyphens.",
      ),
    ).toBeInTheDocument();
    expect(dialog.getByText("Use 1 to 10.")).toBeInTheDocument();
    expect(post).not.toHaveBeenCalled();
  });

  it("rejects an offline project creation without sending it", async ({
    onTestFinished,
  }) => {
    onTestFinished(() => {
      onlineManager.setOnline(true);
    });
    const { user, post, dialog } = await openCreateDialog();
    await fillCreateForm(user, "atlas");
    onlineManager.setOnline(false);
    await user.click(dialog.getByRole("button", { name: "Create project" }));
    expect(await dialog.findByRole("alert")).toHaveTextContent(/offline/);
    expect(post).not.toHaveBeenCalled();
  });
});
