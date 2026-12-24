import { z } from "zod";

import * as projectApi from "@/api/generated/controlPlane.zod";
import { tooBigMessage, trimValue } from "@/components/schemaRules";

const apiProject = projectApi.CreateProjectBody;

export const projectLimits = {
  nameMaxLength: projectApi.createProjectBodyNameMax,
  descriptionMaxLength: projectApi.createProjectBodyDescriptionMax,
  minSandboxes: projectApi.createProjectBodyMaxSandboxesMin,
  maxSandboxes: projectApi.createProjectBodyMaxSandboxesMax,
  minRequirementsDraftTimeout:
    projectApi.createProjectBodyRequirementsDraftTimeoutMinutesMin,
  maxRequirementsDraftTimeout:
    projectApi.createProjectBodyRequirementsDraftTimeoutMinutesMax,
} as const;

const rangeMessages: Record<string, string> = {
  max_sandboxes: `Use ${String(projectLimits.minSandboxes)} to ${String(projectLimits.maxSandboxes)}.`,
  requirements_draft_timeout_minutes: `Use ${String(projectLimits.minRequirementsDraftTimeout)} to ${String(projectLimits.maxRequirementsDraftTimeout)} minutes.`,
};

export const projectSchema = apiProject.extend({
  name: z.preprocess(trimValue, apiProject.shape.name),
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
    return tooBigMessage(issue);
  return rangeMessages[String(issue.path?.[0])];
}
