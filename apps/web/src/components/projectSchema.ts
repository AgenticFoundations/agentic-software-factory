import { z } from "zod";

import * as projectApi from "@/api/generated/controlPlane.zod";

const apiProject = projectApi.CreateProjectBody;

export const projectLimits = {
  nameMaxLength: projectApi.createProjectBodyNameMax,
  descriptionMaxLength: projectApi.createProjectBodyDescriptionMax,
  minSandboxes: projectApi.createProjectBodyMaxSandboxesMin,
  maxSandboxes: projectApi.createProjectBodyMaxSandboxesMax,
} as const;

const sandboxRange = `Use ${String(projectLimits.minSandboxes)} to ${String(projectLimits.maxSandboxes)}.`;

export const projectSchema = apiProject.extend({
  // The API keeps surrounding whitespace, so trim here: "Atlas " would otherwise be a different name.
  name: z.preprocess(
    (value) => (typeof value === "string" ? value.trim() : value),
    apiProject.shape.name,
  ),
});

// Turns the generated schema's constraint failures into messages; the limits themselves come from the API.
export function projectFieldError(
  issue: z.core.$ZodRawIssue,
): string | undefined {
  if (issue.code === "invalid_format")
    // Zod reports a regex check's pattern as the regex literal, slashes included.
    return issue.pattern === String(projectApi.createProjectBodySlugRegExp)
      ? "Use lowercase letters, numbers and internal hyphens."
      : "Remove control characters.";
  if (issue.code === "too_small" && issue.origin === "string")
    return "Enter a project name.";
  if (issue.code === "too_big" && issue.origin === "string")
    return `Use at most ${String(issue.maximum)} characters.`;
  if (
    issue.code === "invalid_type" ||
    issue.code === "too_small" ||
    issue.code === "too_big"
  )
    return sandboxRange;
  return undefined;
}
