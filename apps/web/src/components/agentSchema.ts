import { z } from "zod";

import * as agentApi from "@/api/generated/controlPlane.zod";

export const agentNameMaxLength = agentApi.addProjectAgentBodyNameOneMax;

// The API keeps surrounding whitespace, so trim here; a blank name means "use the default".
export const newAgentSchema = agentApi.AddProjectAgentBody.extend({
  name: z.preprocess((value) => {
    if (typeof value !== "string") return value;
    const trimmed = value.trim();
    return trimmed === "" ? null : trimmed;
  }, agentApi.AddProjectAgentBody.shape.name),
});

// Turns the generated schema's constraint failures into messages; the limits themselves come from the API.
export function agentFieldError(
  issue: z.core.$ZodRawIssue,
): string | undefined {
  if (issue.code === "invalid_format")
    // Zod reports a regex check's pattern as the regex literal, slashes included.
    return issue.pattern === String(agentApi.addProjectAgentBodyAgentKeyRegExp)
      ? "Pick an agent to add."
      : "Remove control characters from the name.";
  if (issue.code === "too_big" && issue.origin === "string")
    return `Use at most ${String(issue.maximum)} characters.`;
  return undefined;
}
