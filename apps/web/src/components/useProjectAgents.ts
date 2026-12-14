import { useQueryClient } from "@tanstack/react-query";

import { getListProjectAgentsQueryKey } from "@/api/generated/controlPlane";
import { throwIfOffline } from "@/components/throwIfOffline";

// Resync whatever the outcome: a lost response can hide a successful write.
export function useProjectAgentCallbacks(projectId: string): {
  networkMode: "always";
  onMutate: () => void;
  onSettled: () => void;
} {
  const client = useQueryClient();
  return {
    networkMode: "always",
    onMutate: throwIfOffline,
    onSettled: () => {
      void client.invalidateQueries({
        queryKey: getListProjectAgentsQueryKey(projectId),
      });
    },
  };
}
