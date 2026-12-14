import Chip from "@mui/material/Chip";
import LinearProgress from "@mui/material/LinearProgress";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import {
  useParams,
  useRouter,
  type ErrorComponentProps,
} from "@tanstack/react-router";
import type { JSX } from "react";

import { useGetAgentDefinitionSuspense } from "@/api/generated/controlPlane";
import { AppBreadcrumb } from "@/components/AppBreadcrumb";
import { Detail } from "@/components/Detail";
import { PageHeading } from "@/components/PageHeading";
import { PageSurface } from "@/components/PageSurface";
import { RetryAlert } from "@/components/RetryAlert";

function ChipList({
  items,
  color,
}: {
  readonly items: readonly string[];
  readonly color?: "secondary";
}): JSX.Element {
  if (items.length === 0)
    return (
      <Typography variant="body2" color="textSecondary">
        None
      </Typography>
    );
  return (
    <div className="flex flex-wrap gap-1">
      {items.map((item) => (
        <Chip
          key={item}
          size="small"
          variant="outlined"
          color={color}
          label={item}
        />
      ))}
    </div>
  );
}

export function AgentDetailPage(): JSX.Element {
  const { agentKey } = useParams({ from: "/agents/$agentKey" });
  const definition = useGetAgentDefinitionSuspense(agentKey).data;
  return (
    <PageSurface>
      <div className="flex flex-col gap-1">
        <AppBreadcrumb root={{ label: "Agents", to: "/agents" }}>
          <Typography variant="body1">{definition.name}</Typography>
        </AppBreadcrumb>
        <PageHeading
          title={definition.name}
          badge={
            <Typography component="code" variant="body2" color="textSecondary">
              {definition.key}
            </Typography>
          }
        />
        <Typography
          variant="body1"
          color="textSecondary"
          className="max-w-prose wrap-anywhere"
        >
          {definition.description}
        </Typography>
      </div>
      <Paper variant="outlined">
        <dl className="m-0 py-1.5">
          <Detail label="System prompt">
            <Typography
              variant="body2"
              component="pre"
              className="m-0 w-full wrap-anywhere whitespace-pre-wrap"
            >
              {definition.system_prompt}
            </Typography>
          </Detail>
          <Detail label="Tools">
            <ChipList items={definition.tools} />
          </Detail>
          <Detail label="Capabilities">
            <ChipList items={definition.capabilities} color="secondary" />
          </Detail>
        </dl>
      </Paper>
    </PageSurface>
  );
}

export function AgentPending(): JSX.Element {
  return (
    <PageSurface>
      <Typography component="h1" className="sr-only">
        Loading agent
      </Typography>
      <LinearProgress aria-label="Loading agent" />
    </PageSurface>
  );
}

export function AgentError({
  error,
}: Readonly<ErrorComponentProps>): JSX.Element {
  const router = useRouter();
  return (
    <PageSurface>
      <div className="flex flex-col gap-1">
        <AppBreadcrumb root={{ label: "Agents", to: "/agents" }} />
        <PageHeading title="Couldn't load agent" />
      </div>
      <RetryAlert
        message={error instanceof Error ? error.message : String(error)}
        onRetry={() => void router.invalidate()}
      />
    </PageSurface>
  );
}
