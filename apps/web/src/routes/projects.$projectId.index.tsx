import { createFileRoute } from "@tanstack/react-router";

import { ProjectOverview } from "@/components/ProjectOverview";

export const Route = createFileRoute("/projects/$projectId/")({
  component: ProjectOverview,
});
