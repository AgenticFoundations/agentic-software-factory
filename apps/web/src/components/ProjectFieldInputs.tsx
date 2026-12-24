import type { JSX } from "react";

import { FormTextField } from "@/components/FormTextField";
import { projectLimits } from "@/components/projectSchema";

export function ProjectNameInput(): JSX.Element {
  return (
    <FormTextField
      required
      name="name"
      label="Project name"
      slotProps={{ htmlInput: { maxLength: projectLimits.nameMaxLength } }}
    />
  );
}

export function ProjectDescriptionInput({
  minRows,
}: {
  readonly minRows: number;
}): JSX.Element {
  return (
    <FormTextField
      multiline
      minRows={minRows}
      name="description"
      label="Description"
      helperText={`What the project is for. Up to ${projectLimits.descriptionMaxLength.toLocaleString("en-US")} characters.`}
      slotProps={{
        htmlInput: { maxLength: projectLimits.descriptionMaxLength },
      }}
    />
  );
}

export function SandboxLimitInput(): JSX.Element {
  return (
    <FormTextField
      required
      type="number"
      name="max_sandboxes"
      label="Sandbox limit"
      helperText={`Maximum concurrent sandboxes, ${String(projectLimits.minSandboxes)} to ${String(projectLimits.maxSandboxes)}.`}
      className="max-w-full sm:w-40"
      slotProps={{
        htmlInput: {
          min: projectLimits.minSandboxes,
          max: projectLimits.maxSandboxes,
        },
      }}
    />
  );
}

export function RequirementsDraftTimeoutInput(): JSX.Element {
  return (
    <FormTextField
      required
      type="number"
      name="requirements_draft_timeout_minutes"
      label="Draft timeout (minutes)"
      helperText={`How long the product manager waits for you to confirm a requirements draft before accepting it as written. ${String(projectLimits.minRequirementsDraftTimeout)} to ${String(projectLimits.maxRequirementsDraftTimeout)} minutes.`}
      className="max-w-full sm:w-56"
      slotProps={{
        htmlInput: {
          min: projectLimits.minRequirementsDraftTimeout,
          max: projectLimits.maxRequirementsDraftTimeout,
        },
      }}
    />
  );
}
