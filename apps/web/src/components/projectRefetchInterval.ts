import type { Project } from "@/api/generated/controlPlane";

const PROJECT_POLL_INTERVAL_MS = 2000;
// Match the initial retry delay for repairs to settled projects.
const RECOVERY_POLL_INTERVAL_MS = 30_000;
const SETTLED_STATES: ReadonlySet<Project["state"]> = new Set([
  "active",
  "stopped",
  "deleted",
]);

export function projectRefetchInterval(
  projects: readonly Project[] = [],
): number | false {
  let interval: number | false = false;
  for (const project of projects) {
    if (!SETTLED_STATES.has(project.state)) {
      interval = PROJECT_POLL_INTERVAL_MS;
      break;
    }
    if (project.state_reason !== null) interval = RECOVERY_POLL_INTERVAL_MS;
  }
  return interval;
}
