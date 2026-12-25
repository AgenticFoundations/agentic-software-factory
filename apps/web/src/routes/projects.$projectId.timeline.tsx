import { createFileRoute } from "@tanstack/react-router";

import { ProjectTimeline } from "@/components/ProjectTimeline";

export const Route = createFileRoute("/projects/$projectId/timeline")({
  component: ProjectTimeline,
});
