import ArrowBack from "@mui/icons-material/ArrowBack";
import SmartToyOutlined from "@mui/icons-material/SmartToyOutlined";
import Avatar from "@mui/material/Avatar";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import LinearProgress from "@mui/material/LinearProgress";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import {
  createLink,
  useParams,
  useRouter,
  type ErrorComponentProps,
} from "@tanstack/react-router";
import type { JSX } from "react";

import { useGetAgentDefinitionSuspense } from "@/api/generated/controlPlane";
import { PageSurface } from "@/components/PageSurface";
import { RetryAlert } from "@/components/RetryAlert";

const BackLink = createLink(Button);

function Detail({
  label,
  children,
}: {
  readonly label: string;
  readonly children: JSX.Element;
}): JSX.Element {
  return (
    <div className="flex flex-col gap-1 p-3 sm:px-4">
      <Typography variant="overline" color="textSecondary">
        {label}
      </Typography>
      {children}
    </div>
  );
}

export function AgentDetailPage(): JSX.Element {
  const { agentKey } = useParams({ from: "/agents/$agentKey" });
  const definition = useGetAgentDefinitionSuspense(agentKey).data;
  return (
    <PageSurface>
      <Box className="flex flex-col gap-1">
        <BackLink
          to="/agents"
          size="small"
          startIcon={<ArrowBack />}
          className="self-start"
        >
          All agents
        </BackLink>
        <div className="flex flex-wrap items-center gap-2">
          <Avatar aria-hidden="true" variant="circular" sx={{ size: 40 }}>
            <SmartToyOutlined />
          </Avatar>
          <Typography component="h1" variant="h4" className="wrap-anywhere">
            {definition.name}
          </Typography>
          <Typography component="code" variant="body2" color="textSecondary">
            {definition.key}
          </Typography>
        </div>
      </Box>
      <Paper variant="outlined" className="divide-y divide-divider">
        <Detail label="What it does">
          <Typography variant="body2" className="max-w-prose wrap-anywhere">
            {definition.description}
          </Typography>
        </Detail>
        <Detail label="System prompt">
          <Typography
            variant="body2"
            component="pre"
            className="m-0 max-w-prose wrap-anywhere whitespace-pre-wrap"
          >
            {definition.system_prompt}
          </Typography>
        </Detail>
        <Detail label="Tools">
          {definition.tools.length === 0 ? (
            <Typography variant="body2" color="textSecondary">
              None
            </Typography>
          ) : (
            <div className="flex flex-wrap gap-1">
              {definition.tools.map((tool) => (
                <Chip key={tool} size="small" variant="outlined" label={tool} />
              ))}
            </div>
          )}
        </Detail>
        <Detail label="Capabilities">
          <div className="flex flex-wrap gap-1">
            {definition.capabilities.map((capability) => (
              <Chip
                key={capability}
                size="small"
                variant="outlined"
                color="secondary"
                label={capability}
              />
            ))}
          </div>
        </Detail>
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
        <BackLink to="/agents" size="small" startIcon={<ArrowBack />}>
          All agents
        </BackLink>
        <Typography component="h1" variant="h4">
          Couldn&apos;t load agent
        </Typography>
      </div>
      <RetryAlert
        message={error instanceof Error ? error.message : String(error)}
        onRetry={() => void router.invalidate()}
      />
    </PageSurface>
  );
}
