import { useParams } from "@tanstack/react-router";

import { type Project, useGetProject } from "@/api/generated/controlPlane";

// Project tabs render under the project page, which already fetched the project; reuse its cache.
export function useCurrentProject(): Project | undefined {
  const { projectId } = useParams({ from: "/projects/$projectId" });
  const { data } = useGetProject(projectId, {
    query: { refetchOnMount: false },
  });
  return data;
}
