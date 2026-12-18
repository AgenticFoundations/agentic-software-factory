import { z } from "zod";

import * as agentApi from "@/api/generated/controlPlane.zod";
import { tooBigMessage, trimValue } from "@/components/schemaRules";

export const agentNameMaxLength = agentApi.addProjectAgentBodyNameOneMax;

// A blank name means "use the default".
export const newAgentSchema = agentApi.AddProjectAgentBody.extend({
  name: z.preprocess((value) => {
    const trimmed = trimValue(value);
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
    return tooBigMessage(issue);
  return undefined;
}
