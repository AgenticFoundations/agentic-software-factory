import { createFileRoute } from "@tanstack/react-router";

import { getListAgentDefinitionsSuspenseQueryOptions } from "@/api/generated/controlPlane";
import {
  AgentsError,
  AgentsPage,
  AgentsPending,
} from "@/components/AgentsPage";

export const Route = createFileRoute("/agents/")({
  loader: ({ context }) =>
    context.queryClient.query({
      ...getListAgentDefinitionsSuspenseQueryOptions(),
      // Seeds the cache once; the page's own query keeps the catalog fresh.
      staleTime: "static",
    }),
  pendingComponent: AgentsPending,
  errorComponent: AgentsError,
  component: AgentsPage,
});
