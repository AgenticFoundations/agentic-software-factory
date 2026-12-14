import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import type { Project } from "@/api/generated/controlPlane";
import {
  otherProject,
  project,
  projectsUrl,
  spyOnAgents,
  spyOnProjectPatch,
} from "@/test/fixtures";
import { openPath } from "@/test/openPath";
import { server } from "@/test/server";
import { openGeneralSettings } from "@/test/settings";
import { stubViewport } from "@/test/viewport";

function serveProjects(...projects: Project[]): void {
  server.use(
    http.get(projectsUrl, () =>
      HttpResponse.json({ items: projects, next_cursor: null }),
    ),
    ...projects.map((item) =>
      http.get(`${projectsUrl}/${item.id}`, () => HttpResponse.json(item)),
    ),
  );
  spyOnAgents();
}

describe("project layout", () => {
  it("keeps one section's draft when the other section saves", async () => {
    serveProjects(project);
    server.use(
      http.patch(`${projectsUrl}/${project.id}`, async ({ request }) =>
        HttpResponse.json({
          ...project,
          ...((await request.json()) as Partial<Project>),
        }),
      ),
    );
    const user = userEvent.setup();
    openPath(`/projects/${project.id}/settings`);
    const resources = within(
      await screen.findByRole("form", { name: "Resource settings" }),
    );
    const limit = resources.getByRole("spinbutton", { name: /Sandbox limit/ });
    await user.clear(limit);
    await user.type(limit, "4");
    const general = within(
      screen.getByRole("form", { name: "General settings" }),
    );
    await user.type(
      general.getByRole("textbox", { name: /Project name/ }),
      " II",
    );
    await user.click(general.getByRole("button", { name: "Save" }));
    expect(await general.findByText("Saved")).toBeInTheDocument();
    expect(limit).toHaveValue(4);
    expect(resources.getByText("Unsaved changes")).toBeInTheDocument();
  });

  it("keeps the typed name and updates untouched fields on a background refetch", async () => {
    let current = project;
    server.use(
      http.get(`${projectsUrl}/${project.id}`, () =>
        HttpResponse.json(current),
      ),
      http.get(projectsUrl, () =>
        HttpResponse.json({ items: [current], next_cursor: null }),
      ),
    );
    const user = userEvent.setup();
    const router = openPath(`/projects/${project.id}/settings`);
    const general = within(
      await screen.findByRole("form", { name: "General settings" }),
    );
    const name = general.getByRole("textbox", { name: /Project name/ });
    await user.type(name, " II");
    current = { ...project, description: "Changed on the server" };
    await router.options.context.queryClient.invalidateQueries();
    await waitFor(() => {
      expect(general.getByRole("textbox", { name: /Description/ })).toHaveValue(
        "Changed on the server",
      );
    });
    expect(name).toHaveValue("Atlas II");
    expect(await general.findByText("Unsaved changes")).toBeInTheDocument();
  });

  it("offers a retry when the project can't load", async () => {
    let isFailing = true;
    server.use(
      http.get(`${projectsUrl}/${project.id}`, () =>
        isFailing
          ? new HttpResponse(null, { status: 503 })
          : HttpResponse.json(project),
      ),
      http.get(projectsUrl, () =>
        HttpResponse.json({ items: [project], next_cursor: null }),
      ),
    );
    spyOnAgents();
    const user = userEvent.setup();
    openPath(`/projects/${project.id}`);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Couldn't load project",
      }),
    ).toBeInTheDocument();
    isFailing = false;
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByRole("heading", { level: 1, name: project.name }),
    ).toBeInTheDocument();
  });

  it("focuses the first invalid field on a rejected save", async () => {
    serveProjects(project);
    const user = userEvent.setup();
    const general = within(await openGeneralSettings());
    const name = general.getByRole("textbox", { name: /Project name/ });
    await user.clear(name);
    await user.click(general.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(name).toHaveFocus();
    });
  });

  it("ignores [ with Meta held", async () => {
    stubViewport();
    serveProjects(project);
    const user = userEvent.setup();
    openPath(`/projects/${project.id}/settings`);
    await screen.findByRole("form", { name: "General settings" });
    await user.keyboard("{Meta>}[[{/Meta}");
    expect(
      screen.getByRole("button", { name: "Collapse sidebar" }),
    ).toBeInTheDocument();
    await user.keyboard("[[");
    expect(
      screen.getByRole("button", { name: "Expand sidebar" }),
    ).toBeInTheDocument();
  });

  it("ignores [ while a dialog is open", async () => {
    stubViewport();
    serveProjects(project);
    const user = userEvent.setup();
    openPath(`/projects/${project.id}/settings`);
    await user.click(
      await screen.findByRole("button", { name: "Delete project" }),
    );
    await screen.findByRole("dialog", { name: `Delete ${project.name}?` });
    await user.keyboard("[[");
    expect(
      screen.getByRole("button", { name: "Collapse sidebar", hidden: true }),
    ).toBeInTheDocument();
  });

  it("restores a cleared field on discard", async () => {
    serveProjects(project);
    const user = userEvent.setup();
    const general = within(await openGeneralSettings());
    const description = general.getByRole("textbox", { name: /Description/ });
    await user.clear(description);
    await user.click(general.getByRole("button", { name: "Discard" }));
    expect(description).toHaveValue(project.description);
    expect(
      general.getByText("Description", { selector: "label" }),
    ).toHaveAttribute("data-shrink", "true");
  });

  it("rejects an empty project name before saving", async () => {
    serveProjects(project);
    const patch = spyOnProjectPatch();
    const user = userEvent.setup();
    const general = within(await openGeneralSettings());
    await user.clear(general.getByRole("textbox", { name: /Project name/ }));
    await user.click(general.getByRole("button", { name: "Save" }));
    expect(
      await general.findByText("Enter a project name."),
    ).toBeInTheDocument();
    expect(patch).not.toHaveBeenCalled();
  });

  it("shows a failed copy in the button itself", async () => {
    serveProjects(project);
    const user = userEvent.setup();
    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(
      new Error("Clipboard blocked"),
    );
    vi.spyOn(console, "warn").mockReturnValue();
    openPath(`/projects/${project.id}/settings`);
    const copy = await screen.findByRole("button", { name: "Copy slug" });
    await user.click(copy);
    expect(
      await within(copy).findByTestId("ErrorOutlineOutlinedIcon"),
    ).toBeInTheDocument();
  });

  it("doesn't open the chat drawer when the window narrows", async () => {
    const resize = stubViewport();
    serveProjects(project);
    openPath(`/projects/${project.id}`);
    expect(
      await screen.findByRole("complementary", { name: "Agent chat" }),
    ).toBeInTheDocument();
    resize(false);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("complementary", { name: "Agent chat" }),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Chat" })).toBeInTheDocument();
  });

  it("toggles the sidebar with [ outside text fields and remembers it", async () => {
    stubViewport();
    serveProjects(project);
    const user = userEvent.setup();
    const router = openPath(`/projects/${project.id}/settings`);
    await user.type(
      await screen.findByRole("textbox", { name: /Project name/ }),
      "[[",
    );
    expect(
      screen.getByRole("button", { name: "Collapse sidebar" }),
    ).toBeInTheDocument();
    await user.click(document.body);
    await user.keyboard("[[");
    expect(
      screen.getByRole("button", { name: "Expand sidebar" }),
    ).toBeInTheDocument();
    await router.navigate({ to: "/" });
    await router.navigate({ to: "/projects" });
    expect(
      await screen.findByRole("button", { name: "Expand sidebar" }),
    ).toBeInTheDocument();
  });

  it("switches to another project from the breadcrumb", async () => {
    serveProjects(project, otherProject);
    const user = userEvent.setup();
    const router = openPath(`/projects/${project.id}`);
    const breadcrumb = within(
      await screen.findByRole("navigation", { name: "Breadcrumb" }),
    );
    await user.click(breadcrumb.getByRole("button", { name: project.name }));
    const menu = within(
      await screen.findByRole("menu", { name: "Switch project" }),
    );
    await user.click(
      await menu.findByRole("menuitem", { name: otherProject.name }),
    );
    expect(
      await screen.findByRole("heading", { level: 1, name: otherProject.name }),
    ).toBeInTheDocument();
    expect(router.state.location.pathname).toBe(`/projects/${otherProject.id}`);
  });

  it("offers a retry when the switcher can't load projects", async () => {
    serveProjects(project);
    let isFailing = true;
    server.use(
      http.get(projectsUrl, () =>
        isFailing
          ? new HttpResponse(null, { status: 503 })
          : HttpResponse.json({
              items: [project, otherProject],
              next_cursor: null,
            }),
      ),
    );
    const user = userEvent.setup();
    openPath(`/projects/${project.id}`);
    await user.click(await screen.findByRole("button", { name: project.name }));
    const menu = within(
      await screen.findByRole("menu", { name: "Switch project" }),
    );
    const retry = await menu.findByRole("menuitem", {
      name: "Couldn't load projects. Retry",
    });
    isFailing = false;
    await user.click(retry);
    expect(
      await menu.findByRole("menuitem", { name: otherProject.name }),
    ).toBeInTheDocument();
  });

  it("offers the color scheme toggle in the app's top bar", async () => {
    serveProjects(project);
    openPath("/projects");
    expect(
      await screen.findByRole("button", {
        name: /^Switch to (dark|light) mode$/,
      }),
    ).toBeInTheDocument();
  });
});
