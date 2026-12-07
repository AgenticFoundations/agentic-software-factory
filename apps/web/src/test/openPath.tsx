import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  createMemoryHistory,
  createRouter,
  RouterProvider,
} from "@tanstack/react-router";
import { render } from "@testing-library/react";
import { vi } from "vitest";

import { router } from "@/router";

export function openPath(path: string): typeof router {
  vi.spyOn(globalThis, "scrollTo").mockReturnValue();
  const testRouter = createRouter({
    routeTree: router.routeTree,
    notFoundMode: router.options.notFoundMode,
    history: createMemoryHistory({ initialEntries: [path] }),
  });
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <RouterProvider router={testRouter} />
    </QueryClientProvider>,
  );
  return testRouter;
}
