import { useQueryClient } from "@tanstack/react-query";

import { getListProjectAgentsQueryKey } from "@/api/generated/controlPlane";

// Resync whatever the outcome: a lost response can hide a successful write.
export function useProjectAgentSync(projectId: string): {
  onSettled: () => void;
} {
  const client = useQueryClient();
  return {
    onSettled: () => {
      void client.invalidateQueries({
        queryKey: getListProjectAgentsQueryKey(projectId),
      });
    },
  };
}
