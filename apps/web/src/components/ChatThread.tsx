import {
  AssistantRuntimeProvider,
  AuiIf,
  ComposerPrimitive,
  ErrorPrimitive,
  MessagePrimitive,
  ThreadPrimitive,
  type TextMessagePartProps,
  type ToolCallMessagePartProps,
  useAui,
  useAuiState,
} from "@assistant-ui/react";
import {
  MarkdownTextPrimitive,
  memoizeMarkdownComponents,
} from "@assistant-ui/react-markdown";
import Send from "@mui/icons-material/Send";
import Stop from "@mui/icons-material/Stop";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import type { JSX } from "react";

import { useChatRuntime } from "@/api/chat";
import { INTERACTION_TOOLS } from "@/api/generated/interactions";
import type { ChatHistory } from "@/api/generated/runtime";
import { AgentAvatar } from "@/components/AgentAvatar";
import { AskUserQuestion } from "@/components/AskUserQuestion";
import { EmptyState } from "@/components/EmptyState";

// Markdown elements take the theme's typography, so the agent's answers read like the rest of the app.
const markdownComponents = memoizeMarkdownComponents({
  p: ({ children }) => <Typography variant="body2">{children}</Typography>,
  a: ({ children, href }) => (
    <Link href={href} target="_blank" rel="noreferrer">
      {children}
    </Link>
  ),
  // An image would load from whatever URL the reply names, and a reply steered by planted text can
  // put conversation data in that URL; it is shown as its text instead.
  img: ({ alt }) => <span>{alt}</span>,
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
    <Paper variant="outlined" component="pre" className="overflow-x-auto p-1">
      {children}
    </Paper>
  ),
  ul: ({ children }) => <ul className="list-disc pl-3">{children}</ul>,
  ol: ({ children }) => <ol className="list-decimal pl-3">{children}</ol>,
});

function MarkdownText(): JSX.Element {
  return (
    <MarkdownTextPrimitive
      className="flex flex-col gap-1 wrap-anywhere"
      components={markdownComponents}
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

function AssistantMessage({
  onReload,
}: {
  readonly onReload: () => void;
}): JSX.Element {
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
          <Alert
            severity="error"
            action={
              <Button color="inherit" size="small" onClick={onReload}>
                Reload conversation
              </Button>
            }
          >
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
  const label = `Message ${agentName}`;
  return (
    <ComposerPrimitive.Root className="flex items-end gap-1 p-2">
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
      <AuiIf condition={({ thread }) => thread.isRunning}>
        <ComposerPrimitive.Cancel asChild>
          <IconButton aria-label="Stop the agent">
            <Stop />
          </IconButton>
        </ComposerPrimitive.Cancel>
      </AuiIf>
      <AuiIf condition={({ thread }) => !thread.isRunning}>
        <ComposerPrimitive.Send asChild>
          <IconButton aria-label="Send message" color="primary">
            <Send />
          </IconButton>
        </ComposerPrimitive.Send>
      </AuiIf>
    </ComposerPrimitive.Root>
  );
}

export function ChatThread({
  projectId,
  agentId,
  agentName,
  threadId,
  chat,
  onReload,
}: {
  readonly projectId: string;
  readonly agentId: string;
  readonly agentName: string;
  readonly threadId: string;
  readonly chat: ChatHistory;
  readonly onReload: () => void;
}): JSX.Element {
  const runtime = useChatRuntime(projectId, agentId, threadId, chat);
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
              message.role === "user" ? (
                <UserMessage />
              ) : (
                <AssistantMessage onReload={onReload} />
              )
            }
          </ThreadPrimitive.Messages>
        </ThreadPrimitive.Viewport>
        <Composer agentName={agentName} />
      </ThreadPrimitive.Root>
    </AssistantRuntimeProvider>
  );
}
