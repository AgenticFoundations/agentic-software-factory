import { useQueryClient } from "@tanstack/react-query";

import {
  getGetProjectQueryKey,
  getListProjectsQueryKey,
  type Project,
} from "@/api/generated/controlPlane";
import type { ApiError } from "@/api/request";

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

export function useLifecycleMutation(): {
  onSuccess: (saved: Project) => Promise<void>;
  onError: (error: ApiError, variables: { projectId: string }) => void;
} {
  const client = useQueryClient();
  const onSuccess = useCacheProject();
  return {
    onSuccess,
    onError: (error, { projectId }) => {
      // Another client may already have changed which actions are valid.
      if (error.status === 409) {
        void client.invalidateQueries({
          queryKey: getGetProjectQueryKey(projectId),
        });
      }
    },
  };
}
