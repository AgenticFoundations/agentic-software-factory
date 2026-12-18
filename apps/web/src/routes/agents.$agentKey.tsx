import { createFileRoute } from "@tanstack/react-router";

import { getGetAgentDefinitionSuspenseQueryOptions } from "@/api/generated/controlPlane";
import { AgentDetailPage } from "@/components/AgentDetailPage";
import { RouteError } from "@/components/RouteError";
import { RoutePending } from "@/components/RoutePending";

export const Route = createFileRoute("/agents/$agentKey")({
  loader: ({ context, params }) =>
    context.queryClient.query({
      ...getGetAgentDefinitionSuspenseQueryOptions(params.agentKey),
      // Seeds the cache once; the page's own query keeps the definition fresh.
      staleTime: "static",
    }),
  pendingComponent: () => <RoutePending title="Loading agent" />,
  errorComponent: (properties) => (
    <RouteError
      {...properties}
      title="Couldn't load agent"
      root={{ label: "Agents", to: "/agents" }}
    />
  ),
  component: AgentDetailPage,
});
