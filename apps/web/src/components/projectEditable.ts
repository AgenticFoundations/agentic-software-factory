import type { Project } from "@/api/generated/controlPlane";

// The control plane refuses agent changes once a project is being or has been deleted.
export function isProjectEditable(project: Project): boolean {
  return project.state !== "deleting" && project.state !== "deleted";
}
