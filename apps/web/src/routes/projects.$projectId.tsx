import { createFileRoute } from "@tanstack/react-router";

import { ProjectPage } from "@/components/ProjectPage";

export const Route = createFileRoute("/projects/$projectId")({
  component: ProjectPage,
});
