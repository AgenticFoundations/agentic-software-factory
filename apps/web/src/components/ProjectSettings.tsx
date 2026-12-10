import Typography from "@mui/material/Typography";
import type { JSX, ReactNode } from "react";

import type { Project } from "@/api/generated/controlPlane";
import { CopyButton } from "@/components/CopyButton";
import { DeleteProject } from "@/components/DeleteProject";
import {
  ProjectDescriptionInput,
  ProjectNameInput,
  SandboxLimitInput,
} from "@/components/ProjectFieldInputs";
import { ProjectSettingsForm } from "@/components/ProjectSettingsForm";
import { SettingsSection } from "@/components/SettingsSection";
import { useCurrentProject } from "@/components/useCurrentProject";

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
    <div className="grid gap-0.5 px-3 py-1.5 sm:grid-cols-3 sm:gap-2">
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
    <dl className="m-0 py-1.5">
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

export function ProjectSettings(): JSX.Element {
  const project = useCurrentProject();
  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <SettingsSection
        title="General"
        description="Shown in the project list and at the top of every project page."
      >
        <ProjectSettingsForm
          project={project}
          fields={["name", "description"]}
          label="General settings"
        >
          <ProjectNameInput />
          <ProjectDescriptionInput minRows={3} />
        </ProjectSettingsForm>
      </SettingsSection>
      <SettingsSection
        title="Resources"
        description="Each sandbox is an isolated pod with no network access or secrets, where agents run project commands. More sandboxes let more agents work in parallel."
      >
        <ProjectSettingsForm
          project={project}
          fields={["max_sandboxes"]}
          label="Resource settings"
        >
          <SandboxLimitInput />
        </ProjectSettingsForm>
      </SettingsSection>
      <SettingsSection
        title="Details"
        description="Identifiers for the API and support requests, and when the project last changed."
      >
        <ProjectDetails project={project} />
      </SettingsSection>
      {project.state !== "deleting" && project.state !== "deleted" && (
        <SettingsSection
          danger
          title="Danger zone"
          description="Actions that change whether the project exists. They ask for confirmation first."
        >
          <DeleteProject project={project} />
        </SettingsSection>
      )}
    </div>
  );
}
