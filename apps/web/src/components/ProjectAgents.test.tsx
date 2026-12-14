import { onlineManager } from "@tanstack/react-query";
import type { queries, BoundFunctions } from "@testing-library/react";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import type {
  Project,
  ProjectAgent,
  ProjectAgentCreate,
} from "@/api/generated/controlPlane";
import {
  agentDefinition,
  agentsUrl,
  project,
  projectAgent,
  projectsUrl,
} from "@/test/fixtures";
import { openPath } from "@/test/openPath";
import { server } from "@/test/server";

const url = `${projectsUrl}/${project.id}`;
const path = `/projects/${project.id}`;

type Handler = (info: { request: Request }) => Response | Promise<Response>;

function serve({
  current = project,
  list = (): Response => HttpResponse.json({ items: [], next_cursor: null }),
  add,
  remove,
}: {
  readonly current?: Project;
  readonly list?: Handler;
  readonly add?: Handler;
  readonly remove?: Handler;
} = {}): void {
  server.use(
    http.get(url, () => HttpResponse.json(current)),
    http.get(projectsUrl, () =>
      HttpResponse.json({ items: [current], next_cursor: null }),
    ),
    http.get(agentsUrl, () => HttpResponse.json({ items: [agentDefinition] })),
    http.get(`${url}/agents`, list),
  );
  if (add) server.use(http.post(`${url}/agents`, add));
  if (remove) server.use(http.delete(`${url}/agents/:agentId`, remove));
}

async function openOverview(): Promise<void> {
  openPath(path);
  await screen.findByRole("heading", { name: "Agents" });
}

async function confirmRemoval(
  user: ReturnType<typeof userEvent.setup>,
  agentName = "greeting-1",
): Promise<void> {
  const section = within(await screen.findByRole("region", { name: "Agents" }));
  await user.click(
    await section.findByRole("button", { name: `Remove ${agentName}` }),
  );
  const dialog = within(
    await screen.findByRole("dialog", { name: `Remove ${agentName}?` }),
  );
  await user.click(dialog.getByRole("button", { name: "Remove agent" }));
}

async function openAddDialogWithFirstAgent(
  user: ReturnType<typeof userEvent.setup>,
): Promise<BoundFunctions<typeof queries>> {
  await user.click(await screen.findByRole("button", { name: "Add agent" }));
  const dialog = within(
    await screen.findByRole("dialog", { name: "Add an agent" }),
  );
  await user.click(await dialog.findByRole("combobox", { name: "Agent" }));
  await user.click(
    await screen.findByRole("option", { name: agentDefinition.name }),
  );
  return dialog;
}

describe("project agents", () => {
  it("lists the project's agents", async () => {
    serve({
      list: () =>
        HttpResponse.json({
          items: [projectAgent(), projectAgent({ name: "greeting-2" })],
          next_cursor: null,
        }),
    });
    await openOverview();
    const section = within(
      await screen.findByRole("region", { name: "Agents" }),
    );
    expect(await section.findByText("greeting-1")).toBeInTheDocument();
    expect(section.getAllByText(agentDefinition.key)).toHaveLength(2);
  });

  it("links each agent to its definition", async () => {
    serve({
      list: () =>
        HttpResponse.json({ items: [projectAgent()], next_cursor: null }),
    });
    await openOverview();
    const link = await screen.findByRole("link", { name: "greeting-1" });
    expect(link).toHaveAttribute(
      "href",
      `/agents/${encodeURIComponent(agentDefinition.key)}`,
    );
  });

  it("shows an empty state and offers to add the first agent", async () => {
    serve();
    await openOverview();
    expect(await screen.findByText("No agents yet")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Add agent" }),
    ).toBeInTheDocument();
  });

  it("offers a retry when the agent list can't load", async () => {
    let isFailing = true;
    serve({
      list: () =>
        isFailing
          ? new HttpResponse(null, { status: 503 })
          : HttpResponse.json({ items: [], next_cursor: null }),
    });
    const user = userEvent.setup();
    openPath(path);
    expect(await screen.findByRole("alert")).toHaveTextContent("503");
    isFailing = false;
    await user.click(screen.getByRole("button", { name: "Retry" }));
    await screen.findByText("No agents yet");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("adds an agent from the catalog and refreshes the list", async () => {
    const items: ProjectAgent[] = [];
    const bodies: ProjectAgentCreate[] = [];
    serve({
      list: () => HttpResponse.json({ items, next_cursor: null }),
      add: async ({ request }) => {
        const body = (await request.json()) as ProjectAgentCreate;
        bodies.push(body);
        const added = projectAgent({
          name: body.name ?? `${body.agent_key}-${String(items.length + 1)}`,
        });
        items.push(added);
        return HttpResponse.json(added, { status: 201 });
      },
    });
    const user = userEvent.setup();
    openPath(path);
    const dialog = await openAddDialogWithFirstAgent(user);
    expect(dialog.getByText(agentDefinition.description)).toBeInTheDocument();
    await user.type(dialog.getByRole("textbox", { name: "Name" }), " Scout ");
    await user.click(dialog.getByRole("button", { name: "Add agent" }));
    expect(await screen.findByText("Scout")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    // The text matcher would pass even untrimmed, so check the request itself.
    expect(bodies).toHaveLength(1);
    expect(bodies[0]?.name).toBe("Scout");
  });

  it("sends no name when the name field is left blank", async () => {
    const bodies: ProjectAgentCreate[] = [];
    serve({
      list: () => HttpResponse.json({ items: [], next_cursor: null }),
      add: async ({ request }) => {
        const body = (await request.json()) as ProjectAgentCreate;
        bodies.push(body);
        return HttpResponse.json(projectAgent(), { status: 201 });
      },
    });
    const user = userEvent.setup();
    openPath(path);
    const dialog = await openAddDialogWithFirstAgent(user);
    await user.click(dialog.getByRole("button", { name: "Add agent" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(bodies).toHaveLength(1);
    expect(bodies[0]?.name).toBeNull();
  });

  it("rejects an add with no agent picked", async () => {
    serve();
    const user = userEvent.setup();
    openPath(path);
    await user.click(await screen.findByRole("button", { name: "Add agent" }));
    const dialog = within(
      await screen.findByRole("dialog", { name: "Add an agent" }),
    );
    await user.click(dialog.getByRole("button", { name: "Add agent" }));
    expect(
      await dialog.findByText("Pick an agent to add."),
    ).toBeInTheDocument();
    await user.click(await dialog.findByRole("combobox", { name: "Agent" }));
    await user.click(
      await screen.findByRole("option", { name: agentDefinition.name }),
    );
    expect(dialog.queryByText("Pick an agent to add.")).not.toBeInTheDocument();
  });

  it("rejects a control character in the agent name", async () => {
    serve();
    const user = userEvent.setup();
    openPath(path);
    const dialog = await openAddDialogWithFirstAgent(user);
    await user.type(
      dialog.getByRole("textbox", { name: "Name" }),
      "Sc\u{200B}out",
    );
    await user.click(dialog.getByRole("button", { name: "Add agent" }));
    expect(
      dialog.getByText("Remove control characters from the name."),
    ).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("explains a rejected add with the server's reason", async () => {
    serve({
      add: () =>
        HttpResponse.json(
          { detail: "The project already has an agent with this name." },
          { status: 409 },
        ),
    });
    const user = userEvent.setup();
    openPath(path);
    const dialog = await openAddDialogWithFirstAgent(user);
    await user.click(dialog.getByRole("button", { name: "Add agent" }));
    expect(await dialog.findByRole("alert")).toHaveTextContent(
      "already has an agent with this name",
    );
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("removes an agent only after confirmation", async () => {
    let isRemoved = false;
    serve({
      list: () =>
        HttpResponse.json({
          items: isRemoved ? [] : [projectAgent()],
          next_cursor: null,
        }),
      remove: () => {
        isRemoved = true;
        return new HttpResponse(null, { status: 204 });
      },
    });
    const user = userEvent.setup();
    openPath(path);
    const section = within(
      await screen.findByRole("region", { name: "Agents" }),
    );
    expect(await section.findByText("greeting-1")).toBeInTheDocument();
    await user.click(
      section.getByRole("button", { name: "Remove greeting-1" }),
    );
    const dialog = within(
      await screen.findByRole("dialog", { name: "Remove greeting-1?" }),
    );
    expect(dialog.getByText(/out of the project for good/)).toBeInTheDocument();
    await user.click(dialog.getByRole("button", { name: "Remove agent" }));
    await waitFor(() => {
      expect(screen.queryByText("greeting-1")).not.toBeInTheDocument();
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("treats a removal whose agent is already gone as done", async () => {
    let isGone = false;
    serve({
      list: () =>
        HttpResponse.json({
          items: isGone ? [] : [projectAgent()],
          next_cursor: null,
        }),
      remove: () => {
        isGone = true;
        return HttpResponse.json(
          { detail: "The project has no agent with this id." },
          { status: 404 },
        );
      },
    });
    const user = userEvent.setup();
    openPath(path);
    await confirmRemoval(user);
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await screen.findByText("No agents yet");
  });

  it("explains a rejected removal with the server's reason", async () => {
    const agent = projectAgent();
    serve({
      list: () => HttpResponse.json({ items: [agent], next_cursor: null }),
      remove: () =>
        HttpResponse.json(
          { detail: "The project is deleted or being deleted." },
          { status: 409 },
        ),
    });
    const user = userEvent.setup();
    openPath(path);
    await confirmRemoval(user, agent.name);
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "deleted or being deleted",
    );
    expect(dialog).toBeInTheDocument();
  });

  it("rejects an offline add without sending it", async ({
    onTestFinished,
  }) => {
    const post = vi.fn((): Response =>
      HttpResponse.json(projectAgent(), { status: 201 }),
    );
    serve({ add: post });
    const user = userEvent.setup();
    onTestFinished(() => {
      onlineManager.setOnline(true);
    });
    openPath(path);
    await user.click(await screen.findByRole("button", { name: "Add agent" }));
    onlineManager.setOnline(false);
    const dialog = within(
      await screen.findByRole("dialog", { name: "Add an agent" }),
    );
    await user.click(dialog.getByRole("combobox", { name: "Agent" }));
    await user.click(
      await screen.findByRole("option", { name: agentDefinition.name }),
    );
    await user.click(dialog.getByRole("button", { name: "Add agent" }));
    expect(await dialog.findByRole("alert")).toHaveTextContent(/offline/);
    expect(post).not.toHaveBeenCalled();
  });

  it.each(["deleting", "deleted"] as const)(
    "hides agent management while the project is %s",
    async (state) => {
      serve({
        current: { ...project, state },
        list: () =>
          HttpResponse.json({ items: [projectAgent()], next_cursor: null }),
      });
      openPath(path);
      expect(await screen.findByText("greeting-1")).toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: "Add agent" }),
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: /Remove/ }),
      ).not.toBeInTheDocument();
    },
  );
});
