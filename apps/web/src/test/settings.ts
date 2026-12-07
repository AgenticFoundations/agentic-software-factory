import { screen } from "@testing-library/react";

import { project } from "@/test/fixtures";
import { openPath } from "@/test/openPath";

export async function openGeneralSettings(): Promise<HTMLElement> {
  openPath(`/projects/${project.id}/settings`);
  return screen.findByRole("form", { name: "General settings" });
}
