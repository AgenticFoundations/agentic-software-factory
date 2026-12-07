import { createFileRoute } from "@tanstack/react-router";

import { ProjectSettings } from "@/components/ProjectSettings";

export const Route = createFileRoute("/projects/$projectId/settings")({
  component: ProjectSettings,
});
