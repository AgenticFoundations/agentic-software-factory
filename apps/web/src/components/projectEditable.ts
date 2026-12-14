import type { Project } from "@/api/generated/controlPlane";

// The control plane refuses changes to a project's settings and agents once
// the project is being or has been deleted.
export function isProjectEditable(project: Project): boolean {
  return project.state !== "deleting" && project.state !== "deleted";
}
