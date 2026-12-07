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
      staleTime: "static",
    }),
  remountDeps: ({ params }) => params.projectId,
  pendingComponent: ProjectPending,
  errorComponent: ProjectError,
  component: ProjectLayout,
});
