import CheckCircleOutlined from "@mui/icons-material/CheckCircleOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useState, type JSX, type ReactNode, type SubmitEvent } from "react";
import { z } from "zod";

import {
  type Project,
  type ProjectUpdate,
  useUpdateProject,
} from "@/api/generated/controlPlane";
import { useCacheProject } from "@/components/useCacheProject";

type EditableField = keyof Required<ProjectUpdate>;

// Each form posts only the fields it renders, so every key is optional.
const editableFields = z
  .object({
    name: z.string().transform((name) => name.trim()),
    description: z.string(),
    max_sandboxes: z.coerce.number(),
  })
  .partial();

function changedFields(project: Project, form: HTMLFormElement): ProjectUpdate {
  const fields = editableFields.parse(Object.fromEntries(new FormData(form)));
  const original = {
    ...project,
    // Browsers normalize textarea line breaks to LF.
    description: project.description.replaceAll("\r\n", "\n"),
  };
  return Object.fromEntries(
    Object.entries(fields).filter(
      ([key, value]) => original[key as EditableField] !== value,
    ),
  );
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

export function SettingsForm({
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
  const [dirty, setDirty] = useState(false);
  const [saved, setSaved] = useState(false);
  const cacheProject = useCacheProject();
  const update = useUpdateProject({
    mutation: {
      onSuccess: async (result) => {
        await cacheProject(result);
        setDirty(false);
        setSaved(true);
      },
    },
  });

  function submit(event: SubmitEvent<HTMLFormElement>): void {
    event.preventDefault();
    const data = changedFields(project, event.currentTarget);
    if (Object.keys(data).length > 0)
      update.mutate({ projectId: project.id, data });
  }
  return (
    <form
      aria-label={label}
      onSubmit={submit}
      onChange={(event) => {
        setDirty(
          Object.keys(changedFields(project, event.currentTarget)).length > 0,
        );
        setSaved(false);
      }}
      onReset={() => {
        setDirty(false);
        update.reset();
      }}
    >
      <fieldset
        // Remount on a saved value so inputs show what the server stored (e.g. a trimmed name).
        key={JSON.stringify(fields.map((field) => project[field]))}
        disabled={update.isPending}
        className="m-0 flex min-w-0 flex-col gap-3 border-0 p-3"
      >
        {children}
        {update.isError && (
          <Alert severity="error">{update.error.message}</Alert>
        )}
      </fieldset>
      <div className="flex flex-wrap items-center justify-end gap-1 border-t border-divider bg-background px-3 py-1.5">
        <SaveStatus dirty={dirty} saved={saved} />
        <Button type="reset" disabled={!dirty || update.isPending}>
          Discard
        </Button>
        <Button
          type="submit"
          variant="contained"
          disabled={!dirty}
          loading={update.isPending}
        >
          Save
        </Button>
      </div>
    </form>
  );
}
