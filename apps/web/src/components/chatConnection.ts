import { HttpAgent, type Message, type RunAgentInput } from "@ag-ui/client";
import {
  ExportedMessageRepository,
  type ThreadHistoryAdapter,
} from "@assistant-ui/react";
import { fromAgUiMessages } from "@assistant-ui/react-ag-ui";

import { getChat, getChatUrl } from "@/api/generated/runtime";
import { ApiError } from "@/api/request";

export interface LoadedChat {
  readonly history: ExportedMessageRepository;
  readonly lastRunId: string | undefined;
}

// The runtime keeps the history and takes only the new turn: what follows the agent's last message.
// A message typed while questions are open goes alone: the runtime reads it as the answer to them.
function newTurn(messages: readonly Message[]): Message[] {
  const lastReply = messages.findLastIndex(
    (message) => message.role === "assistant",
  );
  const turn = messages.slice(lastReply + 1);
  const typed = turn.filter((message) => message.role === "user");
  return typed.length > 0 ? typed : turn;
}

// Each turn names the run the conversation last ended with, so the runtime can refuse a stale view.
class ChatAgent extends HttpAgent {
  private lastRunId: string | undefined;

  constructor(url: string, threadId: string, lastRunId: string | undefined) {
    super({ url, threadId });
    this.lastRunId = lastRunId;
    this.subscribe({
      onRunFinishedEvent: ({ input }) => {
        this.lastRunId = input.runId;
      },
    });
  }

  protected override requestInit(input: RunAgentInput): RequestInit {
    return super.requestInit({
      ...input,
      parentRunId: this.lastRunId,
      messages: newTurn(input.messages),
    });
  }
}

export function chatAgent(
  projectId: string,
  agentId: string,
  threadId: string,
  lastRunId: string | undefined,
): HttpAgent {
  return new ChatAgent(getChatUrl(projectId, agentId), threadId, lastRunId);
}

export async function loadChat(
  projectId: string,
  agentId: string,
  threadId: string,
): Promise<LoadedChat> {
  try {
    const chat = await getChat(projectId, agentId, threadId);
    return {
      history: ExportedMessageRepository.fromArray(
        fromAgUiMessages(chat.messages),
      ),
      lastRunId: chat.last_run_id ?? undefined,
    };
  } catch (error) {
    // A thread is saved with its first finished turn; until then the runtime doesn't know it.
    if (error instanceof ApiError && error.status === 404) {
      return {
        history: ExportedMessageRepository.fromArray([]),
        lastRunId: undefined,
      };
    }
    throw error;
  }
}

// Hands the runtime the history already loaded; each finished turn is saved by the runtime itself.
export function loadedHistory(
  history: ExportedMessageRepository,
): ThreadHistoryAdapter {
  return {
    load: () => Promise.resolve(history),
    append: () => Promise.resolve(),
  };
}
