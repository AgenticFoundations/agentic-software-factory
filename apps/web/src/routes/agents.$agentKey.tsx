import { createFileRoute } from "@tanstack/react-router";

import { getGetAgentDefinitionSuspenseQueryOptions } from "@/api/generated/controlPlane";
import {
  AgentError,
  AgentDetailPage,
  AgentPending,
} from "@/components/AgentDetailPage";

export const Route = createFileRoute("/agents/$agentKey")({
  loader: ({ context, params }) =>
    context.queryClient.query({
      ...getGetAgentDefinitionSuspenseQueryOptions(params.agentKey),
      // Seeds the cache once; the page's own query keeps the definition fresh.
      staleTime: "static",
    }),
  pendingComponent: AgentPending,
  errorComponent: AgentError,
  component: AgentDetailPage,
});
