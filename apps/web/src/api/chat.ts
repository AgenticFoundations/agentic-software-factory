import { HttpAgent, type Message, type RunAgentInput } from "@ag-ui/client";
import {
  type AssistantRuntime,
  ExportedMessageRepository,
} from "@assistant-ui/react";
import { fromAgUiMessages, useAgUiRuntime } from "@assistant-ui/react-ag-ui";
import { useMemo } from "react";

import { INTERACTION_TOOLS } from "@/api/generated/interactions";
import { type ChatHistory, getChatUrl } from "@/api/generated/runtime";
import { fetchOk } from "@/api/request";

const QUESTION_TOOLS = new Set<string>(Object.values(INTERACTION_TOOLS));

// The runtime keeps the history and takes only the new turn: what follows the agent's last message.
function newTurn(messages: readonly Message[]): Message[] {
  const lastReply = messages.findLastIndex(
    (message) => message.role === "assistant",
  );
  const turn = messages.slice(lastReply + 1);
  // A failed turn isn't saved and leaves no reply to cut at, so only the last message typed is new.
  // It goes without the cancelled results assistant-ui adds for open questions: the runtime passes
  // it to the agent as what the user wrote instead.
  const typed = turn.findLast((message) => message.role === "user");
  if (typed !== undefined) return [typed];
  const reply = messages[lastReply];
  const asked = new Set(
    reply?.role === "assistant"
      ? (reply.toolCalls ?? [])
          .filter((call) => QUESTION_TOOLS.has(call.function.name))
          .map((call) => call.id)
      : [],
  );
  // Results of the agent's own tools in the same step were saved with its run.
  return turn.filter(
    (message) => message.role === "tool" && asked.has(message.toolCallId),
  );
}

// Each turn names the run the conversation last ended with, so the runtime can refuse a stale view.
class ChatAgent extends HttpAgent {
  private lastRunId: string | undefined;

  constructor(url: string, threadId: string, lastRunId: string | undefined) {
    super({ url, threadId, fetch: fetchOk });
    this.lastRunId = lastRunId;
    this.subscribe({
      onRunFinishedEvent: (finished) => {
        // A cancelled run isn't saved, so the next turn continues from the one before it.
        if (finished.outcome !== "cancelled") {
          this.lastRunId = finished.input.runId;
        }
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

export function useChatRuntime(
  projectId: string,
  agentId: string,
  threadId: string,
  chat: ChatHistory,
): AssistantRuntime {
  const agent = useMemo(
    () =>
      new ChatAgent(
        getChatUrl(projectId, agentId),
        threadId,
        chat.last_run_id ?? undefined,
      ),
    [projectId, agentId, threadId, chat],
  );
  const adapters = useMemo(() => {
    const history = ExportedMessageRepository.fromArray(
      fromAgUiMessages(chat.messages),
    );
    // Each finished turn is saved by the project runtime itself, so assistant-ui's appends are dropped.
    return {
      history: {
        load: () => Promise.resolve(history),
        append: () => Promise.resolve(),
      },
    };
  }, [chat]);
  return useAgUiRuntime({ agent, adapters });
}
