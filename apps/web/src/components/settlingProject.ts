import type { Project } from "@/api/generated/controlPlane";

const SETTLING_REFETCH_MS = 2000;
const SETTLED_STATES: ReadonlySet<Project["state"]> = new Set([
  "active",
  "stopped",
  "deleted",
]);

export function refetchWhileSettling(
  projects: readonly Project[] | undefined,
): number | false {
  // The reconciler can repair a settled project without changing its state.
  const pending = projects?.some(
    (project) =>
      project.state_reason !== null || !SETTLED_STATES.has(project.state),
  );
  return pending === true ? SETTLING_REFETCH_MS : false;
}
