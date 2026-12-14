import Typography from "@mui/material/Typography";
import type { JSX, ReactNode } from "react";

import type { Project } from "@/api/generated/controlPlane";
import { CopyButton } from "@/components/CopyButton";
import { DeleteProject } from "@/components/DeleteProject";
import { isProjectEditable } from "@/components/projectEditable";
import {
  ProjectDescriptionInput,
  ProjectNameInput,
  SandboxLimitInput,
} from "@/components/ProjectFieldInputs";
import { StartProject, StopProject } from "@/components/ProjectLifecycleAction";
import { ProjectSettingsForm } from "@/components/ProjectSettingsForm";
import { ProjectStateChip } from "@/components/ProjectStateChip";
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

const lifecycleDescriptions = {
  active:
    "Stopping removes all sandboxes and their files. Your settings are kept.",
  stopped: "Starting creates fresh sandboxes using your current settings.",
  creating: "Setting up the project runtime and sandboxes.",
  starting: "Preparing fresh sandboxes for the project.",
  stopping: "Removing the project’s sandboxes and their files.",
  deleting: "Removing project data and resources.",
  deleted: "Project data has been removed. The slug stays reserved.",
} satisfies Record<Project["state"], string>;

function SettingsActionRow({
  title,
  description,
  children,
}: {
  readonly title: ReactNode;
  readonly description: string;
  readonly children: ReactNode;
}): JSX.Element {
  return (
    <div className="grid grid-cols-1 items-center gap-x-3 gap-y-1.5 p-3 @md:grid-cols-actions">
      <div className="flex max-w-prose min-w-0 flex-col items-start gap-1 wrap-anywhere">
        {title}
        <Typography variant="body2" color="textSecondary">
          {description}
        </Typography>
      </div>
      {children}
    </div>
  );
}

export function ProjectSettings(): JSX.Element {
  const project = useCurrentProject();
  const canEdit = isProjectEditable(project);
  return (
    <div className="flex max-w-5xl flex-col gap-6">
      {canEdit && (
        <>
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
            description="Agents run project commands in isolated sandboxes. More sandboxes let more agents work in parallel."
          >
            <ProjectSettingsForm
              project={project}
              fields={["max_sandboxes"]}
              label="Resource settings"
            >
              <SandboxLimitInput />
            </ProjectSettingsForm>
          </SettingsSection>
        </>
      )}
      <SettingsSection
        title="Project lifecycle"
        description="Manage when the project’s sandboxes are running."
      >
        <SettingsActionRow
          title={
            <div role="status">
              <ProjectStateChip state={project.state} />
            </div>
          }
          description={lifecycleDescriptions[project.state]}
        >
          {project.state === "active" && <StopProject project={project} />}
          {project.state === "stopped" && <StartProject project={project} />}
        </SettingsActionRow>
      </SettingsSection>
      <SettingsSection
        title="Details"
        description="Identifiers for the API and support requests, and when the project last changed."
      >
        <ProjectDetails project={project} />
      </SettingsSection>
      {canEdit && (
        <SettingsSection
          danger
          title="Danger zone"
          description="You’ll need the project slug to confirm deletion."
        >
          <SettingsActionRow
            title={
              <Typography variant="subtitle2">Delete this project</Typography>
            }
            description="Permanently removes project data. The slug stays reserved."
          >
            <DeleteProject project={project} />
          </SettingsActionRow>
        </SettingsSection>
      )}
    </div>
  );
}
