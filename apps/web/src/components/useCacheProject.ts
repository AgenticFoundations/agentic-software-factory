import { useQueryClient } from "@tanstack/react-query";

import {
  getGetProjectQueryKey,
  getListProjectsQueryKey,
  type Project,
} from "@/api/generated/controlPlane";

export function useCacheProject(): (saved: Project) => Promise<void> {
  const client = useQueryClient();
  return async (saved) => {
    const queryKey = getGetProjectQueryKey(saved.id);
    // Cancel first so an in-flight fetch started before the save can't overwrite the saved project.
    await client.cancelQueries({ queryKey, exact: true });
    client.setQueryData(queryKey, saved);
    void client.invalidateQueries({ queryKey: getListProjectsQueryKey() });
  };
}
