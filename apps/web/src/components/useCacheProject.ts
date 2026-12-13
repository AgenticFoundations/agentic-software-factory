import { onlineManager, useQueryClient } from "@tanstack/react-query";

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

export function useProjectLifecycleCallbacks(projectId: string): {
  scope: { id: string };
  networkMode: "always";
  onMutate: () => void;
  onSuccess: (saved: Project) => Promise<void>;
  onError: () => void;
} {
  const client = useQueryClient();
  const onSuccess = useCacheProject();
  return {
    // Each write returns a full snapshot. Apply them in submission order per project.
    scope: { id: projectId },
    // Never queue a destructive action for replay on reconnect.
    networkMode: "always",
    onMutate: () => {
      if (!onlineManager.isOnline()) {
        throw new Error("You’re offline. Reconnect and try again.");
      }
    },
    onSuccess,
    onError: () => {
      // A lost response can hide a successful write.
      void client.invalidateQueries({
        queryKey: getGetProjectQueryKey(projectId),
      });
      void client.invalidateQueries({ queryKey: getListProjectsQueryKey() });
    },
  };
}
