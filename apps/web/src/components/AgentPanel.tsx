import Close from "@mui/icons-material/Close";
import CircularProgress from "@mui/material/CircularProgress";
import IconButton from "@mui/material/IconButton";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { queryOptions, useQuery } from "@tanstack/react-query";
import { type JSX, lazy, type ReactNode, Suspense, useState } from "react";

import { type ProjectAgent, useListAgents } from "@/api/generated/runtime";
import { AgentAvatar } from "@/components/AgentAvatar";
import { loadChat } from "@/components/chatConnection";
import { EmptyState } from "@/components/EmptyState";
import { RetryAlert } from "@/components/RetryAlert";
import { useCurrentProject } from "@/components/useCurrentProject";

// The chat runtime and its Markdown renderer load only when a conversation opens.
const ChatThread = lazy(async () => {
  const { ChatThread: thread } = await import("@/components/ChatThread");
  return { default: thread };
});

const CHAT = "chat";
const THREAD_KEY = "asf-chat-thread";

// One conversation per agent and browser: the runtime lists no threads, so the browser keeps its id.
function threadIdFor(agentId: string): string {
  const key = `${THREAD_KEY}:${agentId}`;
  const stored = localStorage.getItem(key);
  if (stored !== null) return stored;
  const created = crypto.randomUUID();
  localStorage.setItem(key, created);
  return created;
}

function Centered({ children }: { readonly children: ReactNode }): JSX.Element {
  return (
    <div className="flex flex-1 flex-col justify-center gap-2 p-2">
      {children}
    </div>
  );
}

function Loading({ label }: { readonly label: string }): JSX.Element {
  return (
    <Centered>
      <div className="flex justify-center">
        <CircularProgress aria-label={label} />
      </div>
    </Centered>
  );
}

function Conversation({
  projectId,
  agent,
}: {
  readonly projectId: string;
  readonly agent: ProjectAgent;
}): JSX.Element {
  const [threadId] = useState(() => threadIdFor(agent.id));
  const history = useQuery(
    queryOptions({
      queryKey: ["chat", projectId, agent.id, threadId],
      queryFn: () => loadChat(projectId, agent.id, threadId),
      // The live thread owns the messages once loaded; refetching would replace a turn in flight.
      staleTime: Infinity,
      gcTime: 0,
    }),
  );
  if (history.isPending) return <Loading label="Loading the conversation" />;
  if (history.isError)
    return (
      <Centered>
        <RetryAlert
          message={`Couldn't load the conversation. ${history.error.message}`}
          onRetry={() => {
            void history.refetch();
          }}
        />
      </Centered>
    );
  return (
    <Suspense fallback={<Loading label="Loading the conversation" />}>
      <ChatThread
        projectId={projectId}
        agentId={agent.id}
        agentName={agent.name}
        threadId={threadId}
        chat={history.data}
      />
    </Suspense>
  );
}

function PanelHeader({
  agents,
  current,
  status,
  onPick,
  onClose,
}: {
  readonly agents: readonly ProjectAgent[];
  readonly current: ProjectAgent | undefined;
  readonly status: string;
  readonly onPick: (agentId: string) => void;
  readonly onClose: () => void;
}): JSX.Element {
  return (
    <header className="mt-1.5 flex h-6 shrink-0 items-center gap-1 px-2">
      <AgentAvatar className="size-4" />
      <div className="flex min-w-0 flex-1 items-baseline gap-1">
        {current !== undefined && agents.length > 1 ? (
          <TextField
            select
            size="small"
            variant="standard"
            value={current.id}
            onChange={(event) => {
              onPick(event.target.value);
            }}
            slotProps={{ htmlInput: { "aria-label": "Agent to chat with" } }}
          >
            {agents.map((agent) => (
              <MenuItem key={agent.id} value={agent.id}>
                {agent.name}
              </MenuItem>
            ))}
          </TextField>
        ) : (
          <Typography component="h2" variant="subtitle2" noWrap>
            {current?.name ?? "Chat"}
          </Typography>
        )}
        <Typography variant="caption" color="textSecondary" noWrap>
          {status}
        </Typography>
      </div>
      <Tooltip title="Hide chat">
        <IconButton size="small" aria-label="Hide chat" onClick={onClose}>
          <Close fontSize="small" />
        </IconButton>
      </Tooltip>
    </header>
  );
}

export function AgentPanel({
  onClose,
}: {
  readonly onClose: () => void;
}): JSX.Element {
  const project = useCurrentProject();
  const isActive = project.state === "active";
  const agents = useListAgents(project.id, { query: { enabled: isActive } });
  const chatAgents = (agents.data?.items ?? []).filter((agent) =>
    agent.capabilities.includes(CHAT),
  );
  const [pickedId, setPickedId] = useState<string>();
  const current =
    chatAgents.find((agent) => agent.id === pickedId) ?? chatAgents[0];

  let body: JSX.Element;
  let status = "Online";
  if (!isActive) {
    status = "Offline";
    body = (
      <Centered>
        <EmptyState avatar={<AgentAvatar />} title="The project isn't running">
          Once it is, brief its agents here and they will plan the work
          together.
        </EmptyState>
      </Centered>
    );
  } else if (agents.isPending) {
    status = "Connecting";
    body = <Loading label="Loading the project's agents" />;
  } else if (agents.isError) {
    status = "Offline";
    body = (
      <Centered>
        <RetryAlert
          message={`Couldn't reach the project. ${agents.error.message}`}
          onRetry={() => {
            void agents.refetch();
          }}
        />
      </Centered>
    );
  } else if (current === undefined) {
    body = (
      <Centered>
        <EmptyState avatar={<AgentAvatar />} title="No agent here chats">
          Add an agent that chats, such as the greeting agent, in Agents.
        </EmptyState>
      </Centered>
    );
  } else {
    body = (
      <Conversation key={current.id} projectId={project.id} agent={current} />
    );
  }

  return (
    <aside
      aria-label="Agent chat"
      className="flex h-full w-45 max-w-screen flex-col bg-paper"
    >
      <PanelHeader
        agents={chatAgents}
        current={current}
        status={status}
        onPick={setPickedId}
        onClose={onClose}
      />
      {body}
    </aside>
  );
}
