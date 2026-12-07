import { createFileRoute } from "@tanstack/react-router";

import { ProjectConfig } from "@/components/ProjectConfig";

export const Route = createFileRoute("/projects/$projectId/settings")({
  component: ProjectConfig,
});
