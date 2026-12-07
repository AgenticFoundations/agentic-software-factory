import { z } from "zod";

// Mirrors the control plane's project constraints so input is rejected before a round trip.
export const projectLimits = {
  nameMaxLength: 100,
  slugMaxLength: 40,
  descriptionMaxLength: 2000,
  minSandboxes: 1,
  maxSandboxes: 10,
} as const;

export const projectSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, "Enter a project name.")
    .max(projectLimits.nameMaxLength),
  slug: z
    .string()
    .regex(
      /^[a-z0-9]([a-z0-9-]{0,38}[a-z0-9])?$/,
      "Use lowercase letters, numbers and internal hyphens.",
    ),
  description: z.string().max(projectLimits.descriptionMaxLength),
  max_sandboxes: z.coerce
    .number<string | number>()
    .int("Use a whole number.")
    .min(projectLimits.minSandboxes, "Use 1 to 10.")
    .max(projectLimits.maxSandboxes, "Use 1 to 10."),
});
