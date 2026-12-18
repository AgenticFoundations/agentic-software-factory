import { createFileRoute } from "@tanstack/react-router";

import { getListAgentDefinitionsSuspenseQueryOptions } from "@/api/generated/controlPlane";
import { AgentsPage } from "@/components/AgentsPage";
import { RouteError } from "@/components/RouteError";
import { RoutePending } from "@/components/RoutePending";

export const Route = createFileRoute("/agents/")({
  loader: ({ context }) =>
    context.queryClient.query({
      ...getListAgentDefinitionsSuspenseQueryOptions(),
      // Seeds the cache once; the page's own query keeps the catalog fresh.
      staleTime: "static",
    }),
  pendingComponent: () => <RoutePending title="Loading agents" />,
  errorComponent: (properties) => (
    <RouteError {...properties} title="Couldn't load agents" />
  ),
  component: AgentsPage,
});
