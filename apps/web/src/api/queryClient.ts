import {
  MutationCache,
  QueryClient,
  onlineManager,
  type QueryClientConfig,
} from "@tanstack/react-query";

// Never queue a write for replay on reconnect; fail fast instead. The cache-level
// guard runs for every mutation, so no component can opt out of it.
function throwIfOffline(): void {
  if (!onlineManager.isOnline()) {
    throw new Error("You’re offline. Reconnect and try again.");
  }
}

export function createAppQueryClient(
  overrides: Omit<QueryClientConfig, "mutationCache"> = {},
): QueryClient {
  const { defaultOptions, ...rest } = overrides;
  return new QueryClient({
    ...rest,
    mutationCache: new MutationCache({ onMutate: throwIfOffline }),
    defaultOptions: {
      ...defaultOptions,
      mutations: {
        ...defaultOptions?.mutations,
        networkMode: "always",
      },
    },
  });
}
