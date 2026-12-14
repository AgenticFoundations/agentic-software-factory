import Add from "@mui/icons-material/Add";
import SmartToyOutlined from "@mui/icons-material/SmartToyOutlined";
import Avatar from "@mui/material/Avatar";
import Button from "@mui/material/Button";
import LinearProgress from "@mui/material/LinearProgress";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import { type UseQueryResult } from "@tanstack/react-query";
import { createLink } from "@tanstack/react-router";
import { useState, type JSX } from "react";

import {
  type ListProjectAgentsQueryError,
  type ProjectAgent,
  type ProjectAgentList,
  useListProjectAgents,
} from "@/api/generated/controlPlane";
import { AddAgentDialog } from "@/components/AddAgentDialog";
import { isProjectEditable } from "@/components/projectEditable";
import { RemoveAgentButton, RemoveAgentDialog } from "@/components/RemoveAgent";
import { RetryAlert } from "@/components/RetryAlert";
import { useCurrentProject } from "@/components/useCurrentProject";

const AgentDefinitionLink = createLink(Link);

function NoAgentsYet(): JSX.Element {
  return (
    <Paper
      variant="outlined"
      className="flex flex-col items-start gap-2 p-3 sm:flex-row sm:items-center"
    >
      <Avatar aria-hidden="true" variant="circular">
        <SmartToyOutlined />
      </Avatar>
      <div className="flex max-w-prose flex-col gap-0.5">
        <Typography variant="subtitle1">No agents yet</Typography>
        <Typography variant="body2" color="textSecondary">
          Add an agent from the catalog to start putting it to work on this
          project.
        </Typography>
      </div>
    </Paper>
  );
}

function AgentRow({
  agent,
  canEdit,
  onRemove,
}: {
  readonly agent: ProjectAgent;
  readonly canEdit: boolean;
  readonly onRemove: (agent: ProjectAgent) => void;
}): JSX.Element {
  return (
    <div className="relative flex items-center gap-2 p-3 sm:gap-3 sm:px-4">
      <Avatar aria-hidden="true" variant="circular">
        <SmartToyOutlined />
      </Avatar>
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <AgentDefinitionLink
          to="/agents/$agentKey"
          params={{ agentKey: agent.agent_key }}
          variant="subtitle1"
          color="inherit"
          underline="hover"
          className="truncate after:absolute after:inset-0"
          title="See what this agent does"
        >
          {agent.name}
        </AgentDefinitionLink>
        <Typography variant="body2" color="textSecondary" className="truncate">
          {agent.agent_key}
        </Typography>
      </div>
      {canEdit && <RemoveAgentButton agent={agent} onRemove={onRemove} />}
    </div>
  );
}

function AgentList({
  agents,
  canEdit,
  onRemove,
}: {
  readonly agents: UseQueryResult<
    ProjectAgentList,
    ListProjectAgentsQueryError
  >;
  readonly canEdit: boolean;
  readonly onRemove: (agent: ProjectAgent) => void;
}): JSX.Element {
  const items = agents.data?.items ?? [];
  return (
    <>
      {agents.isPending && <LinearProgress aria-label="Loading agents" />}
      {agents.isError && (
        <RetryAlert
          message={agents.error.message}
          onRetry={() => void agents.refetch()}
        />
      )}
      {agents.data && items.length === 0 && <NoAgentsYet />}
      {items.length > 0 && (
        <Paper variant="outlined" className="divide-y divide-divider">
          {items.map((agent) => (
            <AgentRow
              key={agent.id}
              agent={agent}
              canEdit={canEdit}
              onRemove={onRemove}
            />
          ))}
        </Paper>
      )}
    </>
  );
}

export function ProjectAgents(): JSX.Element {
  const project = useCurrentProject();
  const canEdit = isProjectEditable(project);
  // The cap of 20 agents per project fits in one page of the default limit.
  const agents = useListProjectAgents(project.id);
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<ProjectAgent | null>(null);
  return (
    <section aria-labelledby="agents-heading" className="flex flex-col gap-1.5">
      <div className="flex items-center justify-between gap-2">
        <Typography id="agents-heading" component="h2" variant="subtitle1">
          Agents
        </Typography>
        {canEdit && (
          <Button
            size="small"
            startIcon={<Add />}
            onClick={() => {
              setAdding(true);
            }}
          >
            Add agent
          </Button>
        )}
      </div>
      <AgentList agents={agents} canEdit={canEdit} onRemove={setRemoving} />
      {adding && (
        <AddAgentDialog
          project={project}
          onClose={() => {
            setAdding(false);
          }}
        />
      )}
      {removing && (
        <RemoveAgentDialog
          project={project}
          agent={removing}
          onClose={() => {
            setRemoving(null);
          }}
        />
      )}
    </section>
  );
}
