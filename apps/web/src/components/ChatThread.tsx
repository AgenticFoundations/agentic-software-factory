import {
  AssistantRuntimeProvider,
  AuiIf,
  ErrorPrimitive,
  MessagePrimitive,
  ThreadPrimitive,
  type TextMessagePartProps,
  type ToolCallMessagePartProps,
  useAui,
  useAuiState,
} from "@assistant-ui/react";
import { useAgUiRuntime } from "@assistant-ui/react-ag-ui";
import { MarkdownTextPrimitive } from "@assistant-ui/react-markdown";
import Send from "@mui/icons-material/Send";
import Stop from "@mui/icons-material/Stop";
import Alert from "@mui/material/Alert";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { type JSX, useMemo } from "react";

import { INTERACTION_TOOLS } from "@/api/generated/interactions";
import { AgentAvatar } from "@/components/AgentAvatar";
import { AskUserQuestion } from "@/components/AskUserQuestion";
import {
  chatAgent,
  type LoadedChat,
  loadedHistory,
} from "@/components/chatConnection";
import { EmptyState } from "@/components/EmptyState";

// Markdown elements take the theme's typography, so the agent's answers read like the rest of the app.
function MarkdownText(): JSX.Element {
  return (
    <MarkdownTextPrimitive
      className="flex flex-col gap-1 wrap-anywhere"
      components={{
        p: ({ children }) => (
          <Typography variant="body2">{children}</Typography>
        ),
        a: ({ children, href }) => (
          <Link href={href} target="_blank" rel="noreferrer">
            {children}
          </Link>
        ),
        h1: ({ children }) => (
          <Typography variant="subtitle1" component="p">
            {children}
          </Typography>
        ),
        h2: ({ children }) => (
          <Typography variant="subtitle2" component="p">
            {children}
          </Typography>
        ),
        h3: ({ children }) => (
          <Typography variant="subtitle2" component="p">
            {children}
          </Typography>
        ),
        li: ({ children }) => (
          <Typography variant="body2" component="li">
            {children}
          </Typography>
        ),
        pre: ({ children }) => (
          <Paper
            variant="outlined"
            component="pre"
            className="overflow-x-auto p-1"
          >
            {children}
          </Paper>
        ),
        ul: ({ children }) => <ul className="list-disc pl-3">{children}</ul>,
        ol: ({ children }) => <ol className="list-decimal pl-3">{children}</ol>,
      }}
    />
  );
}

function ToolCall({ toolName, status }: ToolCallMessagePartProps): JSX.Element {
  return (
    <Typography variant="caption" color="textSecondary">
      {status.type === "running" ? "Using" : "Used"} {toolName}
    </Typography>
  );
}

function UserText({ text }: TextMessagePartProps): JSX.Element {
  return <Typography variant="body2">{text}</Typography>;
}

function UserMessage(): JSX.Element {
  return (
    <MessagePrimitive.Root className="flex justify-end">
      <Paper
        variant="outlined"
        className="max-w-4/5 px-1.5 py-1 wrap-anywhere whitespace-pre-wrap"
      >
        <MessagePrimitive.Parts components={{ Text: UserText }} />
      </Paper>
    </MessagePrimitive.Root>
  );
}

function AssistantMessage(): JSX.Element {
  return (
    <MessagePrimitive.Root className="flex gap-1">
      <AgentAvatar className="size-3" />
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <MessagePrimitive.Parts
          components={{
            Text: MarkdownText,
            tools: {
              by_name: { [INTERACTION_TOOLS.AskUserRequest]: AskUserQuestion },
              Fallback: ToolCall,
            },
          }}
        />
        <MessagePrimitive.Error>
          <Alert severity="error">
            <ErrorPrimitive.Message />
          </Alert>
        </MessagePrimitive.Error>
      </div>
    </MessagePrimitive.Root>
  );
}

function Composer({ agentName }: { readonly agentName: string }): JSX.Element {
  const aui = useAui();
  const text = useAuiState(({ composer }) => composer.text);
  const isRunning = useAuiState(({ thread }) => thread.isRunning);
  const label = `Message ${agentName}`;
  return (
    <form
      className="flex items-end gap-1 p-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (text.trim() === "") return;
        aui.composer.send();
      }}
    >
      <TextField
        multiline
        maxRows={4}
        value={text}
        placeholder={label}
        onChange={(event) => {
          aui.composer.setText(event.target.value);
        }}
        onKeyDown={(event) => {
          if (event.key !== "Enter" || event.shiftKey) return;
          event.preventDefault();
          event.currentTarget.closest("form")?.requestSubmit();
        }}
        slotProps={{ htmlInput: { "aria-label": label } }}
        className="flex-1"
      />
      {isRunning ? (
        <IconButton
          aria-label="Stop the agent"
          onClick={() => {
            aui.thread.cancelRun();
          }}
        >
          <Stop />
        </IconButton>
      ) : (
        <IconButton
          type="submit"
          aria-label="Send message"
          color="primary"
          disabled={text.trim() === ""}
        >
          <Send />
        </IconButton>
      )}
    </form>
  );
}

export function ChatThread({
  projectId,
  agentId,
  agentName,
  threadId,
  chat,
}: {
  readonly projectId: string;
  readonly agentId: string;
  readonly agentName: string;
  readonly threadId: string;
  readonly chat: LoadedChat;
}): JSX.Element {
  const agent = useMemo(
    () => chatAgent(projectId, agentId, threadId, chat.lastRunId),
    [projectId, agentId, threadId, chat.lastRunId],
  );
  const adapters = useMemo(
    () => ({ history: loadedHistory(chat.history) }),
    [chat.history],
  );
  const runtime = useAgUiRuntime({ agent, adapters });
  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ThreadPrimitive.Root className="flex min-h-0 flex-1 flex-col">
        <ThreadPrimitive.Viewport
          role="log"
          aria-label="Conversation"
          className="flex flex-1 flex-col gap-2 overflow-y-auto px-2 py-1"
        >
          <AuiIf condition={({ thread }) => thread.isEmpty}>
            <EmptyState
              avatar={<AgentAvatar />}
              title="No conversation yet"
              headingLevel="h3"
            >
              Brief {agentName} here: what you want built and for whom.
            </EmptyState>
          </AuiIf>
          <ThreadPrimitive.Messages>
            {({ message }) =>
              message.role === "user" ? <UserMessage /> : <AssistantMessage />
            }
          </ThreadPrimitive.Messages>
        </ThreadPrimitive.Viewport>
        <Composer agentName={agentName} />
      </ThreadPrimitive.Root>
    </AssistantRuntimeProvider>
  );
}
