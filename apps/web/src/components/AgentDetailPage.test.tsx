import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { agentDefinition, agentsUrl } from "@/test/fixtures";
import { openPath } from "@/test/openPath";
import { server } from "@/test/server";
import { stubViewport } from "@/test/viewport";

const detailUrl = `${agentsUrl}/${agentDefinition.key}`;
const path = `/agents/${agentDefinition.key}`;

describe("agent detail page", () => {
  it("shows the agent's purpose, prompt, tools and capabilities", async () => {
    server.use(http.get(detailUrl, () => HttpResponse.json(agentDefinition)));
    openPath(path);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: agentDefinition.name,
      }),
    ).toBeInTheDocument();
    expect(screen.getByText(agentDefinition.key)).toBeInTheDocument();
    expect(screen.getByText(agentDefinition.description)).toBeInTheDocument();
    expect(screen.getByText(agentDefinition.system_prompt)).toBeInTheDocument();
    expect(screen.getByText("None")).toBeInTheDocument();
    expect(screen.getByText("chat")).toBeInTheDocument();
  });

  it("offers a retry when the agent can't load", async () => {
    let isFailing = true;
    server.use(
      http.get(detailUrl, () =>
        isFailing
          ? new HttpResponse(null, { status: 503 })
          : HttpResponse.json(agentDefinition),
      ),
    );
    const user = userEvent.setup();
    openPath(path);
    expect(
      await screen.findByRole("heading", { name: "Couldn't load agent" }),
    ).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("503");
    isFailing = false;
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: agentDefinition.name,
      }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("explains a missing agent and offers the way back", async () => {
    stubViewport(false);
    const user = userEvent.setup();
    server.use(
      http.get(agentsUrl, () => HttpResponse.json({ items: [] })),
      http.get(detailUrl, () =>
        HttpResponse.json(
          { detail: "No agent definition has this key." },
          { status: 404 },
        ),
      ),
    );
    openPath(path);
    expect(
      await screen.findByRole("heading", { name: "Couldn't load agent" }),
    ).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "No agent definition has this key.",
    );
    await user.click(screen.getByRole("link", { name: "Agents" }));
    expect(
      await screen.findByRole("heading", { name: "No agents yet" }),
    ).toBeInTheDocument();
  });
});
