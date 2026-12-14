import { onlineManager, useQueryClient } from "@tanstack/react-query";

import { getListProjectAgentsQueryKey } from "@/api/generated/controlPlane";

// Shared by the agent writes: resync the list whatever the outcome, and fail
// fast offline instead of queueing a write for replay.
export function useProjectAgentCallbacks(projectId: string): {
  networkMode: "always";
  onMutate: () => void;
  onSuccess: () => void;
  onError: () => void;
} {
  const client = useQueryClient();
  const resync = (): void => {
    void client.invalidateQueries({
      queryKey: getListProjectAgentsQueryKey(projectId),
    });
  };
  return {
    networkMode: "always",
    onMutate: () => {
      if (!onlineManager.isOnline()) {
        throw new Error("You’re offline. Reconnect and try again.");
      }
    },
    onSuccess: resync,
    // A lost response can hide a successful write.
    onError: resync,
  };
}
