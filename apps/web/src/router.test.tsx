import {
  createMemoryHistory,
  createRouter,
  RouterProvider,
} from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { router } from "@/router";

function openPath(path: string): typeof router {
  vi.spyOn(globalThis, "scrollTo").mockReturnValue();
  const testRouter = createRouter({
    routeTree: router.routeTree,
    history: createMemoryHistory({ initialEntries: [path] }),
  });
  render(<RouterProvider router={testRouter} />);
  return testRouter;
}

describe("routes", () => {
  it("shows the hello world page at the index route", async () => {
    openPath("/");

    expect(
      await screen.findByRole("heading", { level: 1, name: "Hello, world" }),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });

  it.each(["/missing", "/projects/missing/agents"])(
    "shows the 404 page for %s inside the app shell and offers a route home",
    async (path) => {
      const user = userEvent.setup();
      const testRouter = openPath(path);

      expect(
        await screen.findByRole("heading", {
          level: 1,
          name: "Page not found",
        }),
      ).toBeInTheDocument();
      expect(testRouter.state.location.pathname).toBe(path);
      expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
      expect(screen.getByRole("banner")).toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: /^Switch to (dark|light) mode$/ }),
      ).toBeInTheDocument();

      const homeLink = screen.getByRole("link", { name: "Back to home" });
      expect(homeLink).toHaveAttribute("href", "/");
      await user.click(homeLink);

      expect(
        await screen.findByRole("heading", { level: 1, name: "Hello, world" }),
      ).toBeInTheDocument();
      expect(testRouter.state.location.pathname).toBe("/");
    },
  );
});
