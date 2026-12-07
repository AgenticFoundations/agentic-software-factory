import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useParams } from "@tanstack/react-router";
import type { JSX, ReactNode } from "react";

import { type Project, useGetProject } from "@/api/generated/controlPlane";
import { CopyButton } from "@/components/CopyButton";
import { DeleteProject } from "@/components/DeleteProject";
import { SettingsForm } from "@/components/SettingsForm";
import { SettingsSection } from "@/components/SettingsSection";

const timestampFormat = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeStyle: "short",
});

function Timestamp({ value }: { readonly value: string }): JSX.Element {
  return (
    <time dateTime={value}>{timestampFormat.format(new Date(value))}</time>
  );
}

function Detail({
  label,
  hint,
  children,
}: {
  readonly label: string;
  readonly hint?: string;
  readonly children: ReactNode;
}): JSX.Element {
  return (
    <div className="grid gap-0.5 px-3 py-2 sm:grid-cols-3 sm:gap-2">
      <dt>
        <Typography variant="body2" color="textSecondary">
          {label}
        </Typography>
      </dt>
      <dd className="m-0 flex min-w-0 flex-col sm:col-span-2">
        <div className="flex min-h-4 min-w-0 items-center gap-0.5 wrap-anywhere">
          {children}
        </div>
        {hint !== undefined && (
          <Typography variant="caption" color="textSecondary">
            {hint}
          </Typography>
        )}
      </dd>
    </div>
  );
}

function ProjectDetails({
  project,
}: {
  readonly project: Project;
}): JSX.Element {
  return (
    <dl className="m-0 divide-y divide-divider">
      <Detail label="Project ID">
        <Typography component="code" variant="body2">
          {project.id}
        </Typography>
        <CopyButton value={project.id} label="project ID" />
      </Detail>
      <Detail label="Slug" hint="Permanent; never reused by another project.">
        <Typography component="code" variant="body2">
          {project.slug}
        </Typography>
        <CopyButton value={project.slug} label="slug" />
      </Detail>
      <Detail label="Harness version" hint="Fixed when the project is created.">
        <Typography component="code" variant="body2">
          v{project.harness_version}
        </Typography>
      </Detail>
      <Detail label="Created">
        <Typography variant="body2">
          <Timestamp value={project.created_at} />
        </Typography>
      </Detail>
      <Detail label="Last updated">
        <Typography variant="body2">
          <Timestamp value={project.updated_at} />
        </Typography>
      </Detail>
    </dl>
  );
}

export function ProjectConfig(): JSX.Element | null {
  const { projectId } = useParams({ from: "/projects/$projectId" });
  const { data: project } = useGetProject(projectId, {
    query: { refetchOnMount: false },
  });
  if (!project) return null;
  return (
    <section aria-labelledby="configuration" className="flex flex-col gap-4">
      <div className="flex flex-col gap-0.5">
        <Typography id="configuration" variant="h5" component="h2">
          Configuration
        </Typography>
        <Typography variant="body2" color="textSecondary">
          How this project appears and how much its agents may run at once.
        </Typography>
      </div>
      <SettingsSection
        title="General"
        description="Shown in the project list and at the top of every workspace page."
      >
        <SettingsForm
          project={project}
          fields={["name", "description"]}
          label="General settings"
        >
          <TextField
            required
            label="Project name"
            name="name"
            defaultValue={project.name}
            slotProps={{ htmlInput: { maxLength: 100, pattern: ".*\\S.*" } }}
          />
          <TextField
            multiline
            minRows={3}
            label="Description"
            name="description"
            defaultValue={project.description}
            helperText="What the project is for. Up to 2,000 characters."
            slotProps={{ htmlInput: { maxLength: 2000 } }}
          />
        </SettingsForm>
      </SettingsSection>
      <SettingsSection
        title="Resources"
        description="Each sandbox is an isolated pod with no network access or secrets, where agents run project commands. More sandboxes let more agents work in parallel."
      >
        <SettingsForm
          project={project}
          fields={["max_sandboxes"]}
          label="Resource settings"
        >
          <TextField
            required
            type="number"
            label="Sandbox limit"
            name="max_sandboxes"
            defaultValue={project.max_sandboxes}
            helperText="Maximum concurrent sandboxes, 1 to 10."
            className="max-w-full sm:w-40"
            slotProps={{ htmlInput: { min: 1, max: 10 } }}
          />
        </SettingsForm>
      </SettingsSection>
      <SettingsSection
        title="Details"
        description="Identifiers for the API and support requests, and when the project last changed."
      >
        <ProjectDetails project={project} />
      </SettingsSection>
      {project.status !== "deleted" && (
        <SettingsSection
          danger
          title="Danger zone"
          description="Actions that change whether the project exists. They ask for confirmation first."
        >
          <DeleteProject project={project} />
        </SettingsSection>
      )}
    </section>
  );
}
