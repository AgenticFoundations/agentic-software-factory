import type { QueryClient } from "@tanstack/react-query";
import { Router, type RouterHistory } from "@tanstack/react-router";

import { routeTree } from "@/routeTree.gen";

export function createAppRouter(
  queryClient: QueryClient,
  history?: RouterHistory,
): Router<typeof routeTree> {
  return new Router({
    routeTree,
    history,
    context: { queryClient },
    // Query owns data freshness; the router's own preload cache would serve stale loader data.
    defaultPreloadStaleTime: 0,
    notFoundMode: "root",
  });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof createAppRouter>;
  }
}
