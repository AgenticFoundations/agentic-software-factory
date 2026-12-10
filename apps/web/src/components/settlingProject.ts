import type { Project } from "@/api/generated/controlPlane";

// A project in an -ing state settles in the background within seconds; polling shows when it does.
const SETTLING_REFETCH_MS = 2000;
const SETTLED_STATES: ReadonlySet<Project["state"]> = new Set([
  "active",
  "stopped",
  "deleted",
]);

export function refetchWhileSettling(
  projects: readonly Project[] | undefined,
): number | false {
  return projects?.some((project) => !SETTLED_STATES.has(project.state)) ===
    true
    ? SETTLING_REFETCH_MS
    : false;
}
