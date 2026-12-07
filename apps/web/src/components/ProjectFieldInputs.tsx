import type { JSX } from "react";

import { FormTextField } from "@/components/FormTextField";
import { projectLimits } from "@/components/projectFields";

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
      helperText="What the project is for. Up to 2,000 characters."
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
      helperText="Maximum concurrent sandboxes, 1 to 10."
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
