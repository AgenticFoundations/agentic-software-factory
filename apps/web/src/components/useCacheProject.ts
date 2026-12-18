import { useQueryClient, type QueryClient } from "@tanstack/react-query";

import {
  getGetProjectQueryKey,
  getListProjectsInfiniteQueryKey,
  getListProjectsQueryKey,
  type Project,
} from "@/api/generated/controlPlane";

// The infinite list starts with its own key prefix, so it is invalidated separately.
export function invalidateProjectLists(client: QueryClient): void {
  void client.invalidateQueries({
    queryKey: getListProjectsInfiniteQueryKey(),
  });
  void client.invalidateQueries({ queryKey: getListProjectsQueryKey() });
}

export function useCacheProject(): (saved: Project) => Promise<void> {
  const client = useQueryClient();
  return async (saved) => {
    const queryKey = getGetProjectQueryKey(saved.id);
    // Cancel first so an in-flight fetch started before the save can't overwrite the saved project.
    await client.cancelQueries({ queryKey, exact: true });
    client.setQueryData(queryKey, saved);
    invalidateProjectLists(client);
  };
}
