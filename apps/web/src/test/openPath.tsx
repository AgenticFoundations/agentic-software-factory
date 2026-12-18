import { QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, RouterProvider } from "@tanstack/react-router";
import { render } from "@testing-library/react";
import { vi } from "vitest";

import { createAppQueryClient } from "@/api/queryClient";
import { createAppRouter } from "@/router";

export function openPath(path: string): ReturnType<typeof createAppRouter> {
  vi.spyOn(globalThis, "scrollTo").mockReturnValue();
  const queryClient = createAppQueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const router = createAppRouter(
    queryClient,
    createMemoryHistory({ initialEntries: [path] }),
  );
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return router;
}
