import { createFileRoute } from "@tanstack/react-router";

import { getGetProjectSuspenseQueryOptions } from "@/api/generated/controlPlane";
import { ProjectLayout } from "@/components/ProjectLayout";
import { RouteError } from "@/components/RouteError";
import { RoutePending } from "@/components/RoutePending";

export const Route = createFileRoute("/projects/$projectId")({
  loader: ({ context, params }) =>
    context.queryClient.query({
      ...getGetProjectSuspenseQueryOptions(params.projectId),
      // Seeds the cache once; the page's own query keeps the project fresh.
      staleTime: "static",
    }),
  // Switching projects remounts the layout, so drafts and the chat dock don't carry over.
  remountDeps: ({ params }) => params.projectId,
  pendingComponent: () => <RoutePending title="Loading project" />,
  errorComponent: (properties) => (
    <RouteError
      {...properties}
      title="Couldn't load project"
      root={{ label: "Projects", to: "/projects" }}
    />
  ),
  component: ProjectLayout,
});
