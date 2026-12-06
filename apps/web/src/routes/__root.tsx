import { createRootRoute } from "@tanstack/react-router";

import { AppShell } from "@/components/AppShell";
import { NotFoundPage } from "@/components/NotFoundPage";

export const Route = createRootRoute({
  component: AppShell,
  notFoundComponent: NotFoundPage,
});
