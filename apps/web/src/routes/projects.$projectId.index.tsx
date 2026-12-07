import { createFileRoute } from "@tanstack/react-router";

import { ProjectChat } from "@/components/ProjectChat";

export const Route = createFileRoute("/projects/$projectId/")({
  component: ProjectChat,
});
