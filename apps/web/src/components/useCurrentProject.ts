import { useParams } from "@tanstack/react-router";

import {
  type Project,
  useGetProjectSuspense,
} from "@/api/generated/controlPlane";
import { projectRefetchInterval } from "@/components/projectRefetchInterval";

// Valid only inside a project's pages, which load the project before rendering, so this never suspends.
export function useCurrentProject(): Project {
  const { projectId } = useParams({ from: "/projects/$projectId" });
  return useGetProjectSuspense(projectId, {
    query: {
      refetchInterval: ({ state }) =>
        projectRefetchInterval(state.data && [state.data]),
    },
  }).data;
}
