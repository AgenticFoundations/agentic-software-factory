import { createFileRoute } from "@tanstack/react-router";

import { ProjectBoard } from "@/components/ProjectBoard";

export const Route = createFileRoute("/projects/$projectId/board")({
  component: ProjectBoard,
});
