import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { agentDefinition, agentsUrl, spyOnAgents } from "@/test/fixtures";
import { openPath } from "@/test/openPath";
import { server } from "@/test/server";

describe("agents page", () => {
  it("lists the agent catalog from the control plane", async () => {
    spyOnAgents();
    openPath("/agents");
    const table = await screen.findByRole("table", {
      name: "Agent definitions",
    });
    expect(
      within(table).getByRole("row", { name: /Greeting agent/ }),
    ).toHaveTextContent(agentDefinition.description);
  });

  it("links each agent to its detail page", async () => {
    spyOnAgents();
    server.use(
      http.get(`${agentsUrl}/:agentKey`, () =>
        HttpResponse.json(agentDefinition),
      ),
    );
    const user = userEvent.setup();
    const router = openPath("/agents");
    const table = await screen.findByRole("table", {
      name: "Agent definitions",
    });
    const link = within(table).getByRole("link", {
      name: agentDefinition.name,
    });
    expect(link).toHaveAttribute("href", `/agents/${agentDefinition.key}`);
    await user.click(link);
    expect(router.state.location.pathname).toBe(
      `/agents/${agentDefinition.key}`,
    );
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: agentDefinition.name,
      }),
    ).toBeInTheDocument();
  });

  it("offers a retry when the catalog can't load", async () => {
    let isFailing = true;
    server.use(
      http.get(agentsUrl, () =>
        isFailing
          ? new HttpResponse(null, { status: 503 })
          : HttpResponse.json({ items: [agentDefinition] }),
      ),
    );
    const user = userEvent.setup();
    openPath("/agents");
    expect(await screen.findByRole("alert")).toHaveTextContent("503");
    isFailing = false;
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByRole("table", { name: "Agent definitions" }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows an empty catalog without crashing", async () => {
    server.use(http.get(agentsUrl, () => HttpResponse.json({ items: [] })));
    openPath("/agents");
    expect(
      await screen.findByRole("heading", { name: "No agents yet" }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});
