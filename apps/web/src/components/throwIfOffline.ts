import { onlineManager } from "@tanstack/react-query";

// Never queue a write for replay on reconnect; fail fast instead.
export function throwIfOffline(): void {
  if (!onlineManager.isOnline()) {
    throw new Error("You’re offline. Reconnect and try again.");
  }
}
