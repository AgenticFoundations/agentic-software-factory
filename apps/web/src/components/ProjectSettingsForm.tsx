import { zodResolver } from "@hookform/resolvers/zod";
import CheckCircleOutlined from "@mui/icons-material/CheckCircleOutlined";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import type { JSX, ReactNode } from "react";
import { FormProvider, useForm } from "react-hook-form";
import type { z } from "zod";

import { type Project, useUpdateProject } from "@/api/generated/controlPlane";
import { MutationError } from "@/components/MutationError";
import { projectFieldError, projectSchema } from "@/components/projectSchema";
import { useProjectSync } from "@/components/useProjectSync";

type EditableField =
  | "name"
  | "description"
  | "max_sandboxes"
  | "requirements_draft_timeout_minutes";

const editableSchema = projectSchema.omit({ slug: true }).partial();

function editableValues(
  project: Project,
  fields: readonly EditableField[],
): z.input<typeof editableSchema> {
  const values = {
    name: project.name,
    // Browsers normalize textarea line breaks to LF; normalize the stored value too so a CRLF description isn't an edit.
    description: project.description.replaceAll("\r\n", "\n"),
    max_sandboxes: project.max_sandboxes,
    requirements_draft_timeout_minutes:
      project.requirements_draft_timeout_minutes,
  };
  return Object.fromEntries(fields.map((field) => [field, values[field]]));
}

function SaveStatus({
  dirty,
  saved,
}: {
  readonly dirty: boolean;
  readonly saved: boolean;
}): JSX.Element {
  return (
    <div aria-live="polite" className="mr-auto flex items-center gap-0.5">
      {dirty && (
        <Typography variant="body2" color="textSecondary">
          Unsaved changes
        </Typography>
      )}
      {!dirty && saved && (
        <>
          <CheckCircleOutlined fontSize="small" color="success" />
          <Typography variant="body2" color="textSecondary">
            Saved
          </Typography>
        </>
      )}
    </div>
  );
}

export function ProjectSettingsForm({
  project,
  fields,
  label,
  children,
}: {
  readonly project: Project;
  readonly fields: readonly EditableField[];
  readonly label: string;
  readonly children: ReactNode;
}): JSX.Element {
  const form = useForm({
    resolver: zodResolver(editableSchema, { error: projectFieldError }),
    values: editableValues(project, fields),
    // A refetch updates untouched fields but keeps what the user is typing.
    resetOptions: { keepDirtyValues: true },
  });
  const lifecycle = useProjectSync(project.id);
  const update = useUpdateProject({
    mutation: {
      ...lifecycle,
      onSuccess: async (saved) => {
        await lifecycle.onSuccess(saved);
        // Explicit resets inherit resetOptions, so turn draft-keeping off for these.
        form.reset(editableValues(saved, fields), { keepDirtyValues: false });
      },
    },
  });
  const { isDirty, dirtyFields } = form.formState;
  const submit = form.handleSubmit((values) => {
    const changes = Object.fromEntries(
      (Object.keys(values) as EditableField[]).flatMap((field) =>
        dirtyFields[field] === true ? [[field, values[field]]] : [],
      ),
    );
    update.mutate({ projectId: project.id, data: changes });
  });

  return (
    <FormProvider {...form}>
      <form
        aria-label={label}
        noValidate
        onSubmit={(event) => void submit(event)}
      >
        <fieldset
          disabled={update.isPending}
          className="m-0 flex min-w-0 flex-col gap-2.5 border-0 p-3 pb-2"
        >
          {children}
          <MutationError mutation={update} />
        </fieldset>
        <div className="flex flex-wrap items-center justify-end gap-1 px-3 pb-3">
          <SaveStatus dirty={isDirty} saved={update.isSuccess} />
          <Button
            disabled={!isDirty || update.isPending}
            onClick={() => {
              form.reset(undefined, { keepDirtyValues: false });
              update.reset();
            }}
          >
            Discard
          </Button>
          <Button
            type="submit"
            variant="contained"
            disabled={!isDirty}
            loading={update.isPending}
          >
            Save
          </Button>
        </div>
      </form>
    </FormProvider>
  );
}
