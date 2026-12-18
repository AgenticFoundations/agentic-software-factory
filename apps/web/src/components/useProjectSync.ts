import { useQueryClient } from "@tanstack/react-query";

import {
  getGetProjectQueryKey,
  getListProjectsQueryKey,
  type Project,
} from "@/api/generated/controlPlane";
import { useCacheProject } from "@/components/useCacheProject";

// Every project write returns a full snapshot; these callbacks keep the cache
// consistent with the server whichever outcome arrives.
export function useProjectSync(projectId: string): {
  scope: { id: string };
  onSuccess: (saved: Project) => Promise<void>;
  onError: () => void;
} {
  const client = useQueryClient();
  const onSuccess = useCacheProject();
  return {
    // Apply snapshots in submission order so a pending save is not overwritten.
    scope: { id: projectId },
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
