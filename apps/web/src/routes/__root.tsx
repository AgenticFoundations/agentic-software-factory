import type { QueryClient } from "@tanstack/react-query";
import { createRootRouteWithContext } from "@tanstack/react-router";

import { NotFoundPage } from "@/components/NotFoundPage";
import { RootLayout } from "@/components/RootLayout";

export const Route = createRootRouteWithContext<{
  queryClient: QueryClient;
  appChrome?: boolean;
}>()({
  component: RootLayout,
  notFoundComponent: NotFoundPage,
});
