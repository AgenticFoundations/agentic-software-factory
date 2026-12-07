import { createFileRoute } from "@tanstack/react-router";

import { getGetProjectSuspenseQueryOptions } from "@/api/generated/controlPlane";
import {
  ProjectError,
  ProjectLayout,
  ProjectPending,
} from "@/components/ProjectLayout";

export const Route = createFileRoute("/projects/$projectId")({
  loader: ({ context, params }) =>
    context.queryClient.query({
      ...getGetProjectSuspenseQueryOptions(params.projectId),
      // Seeds the cache once; the page's own query keeps the project fresh.
      staleTime: "static",
    }),
  // Switching projects remounts the layout, so drafts and the chat dock don't carry over.
  remountDeps: ({ params }) => params.projectId,
  pendingComponent: ProjectPending,
  errorComponent: ProjectError,
  component: ProjectLayout,
});
