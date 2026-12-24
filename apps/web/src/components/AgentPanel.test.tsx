import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import {
  project,
  projectsUrl,
  runtimeAgent,
  serveProject,
} from "@/test/fixtures";
import { openPath } from "@/test/openPath";
import { server } from "@/test/server";
import { stubViewport } from "@/test/viewport";

const runtimeUrl = `${projectsUrl}/${project.id}/runtime`;
const chatUrl = `${runtimeUrl}/agents/${runtimeAgent.id}/chat`;
const QUESTIONS = {
  questions: [
    {
      header: "Users",
      question: "Who uses it?",
      options: [{ label: "Bakers" }, { label: "Shoppers" }],
    },
  ],
};

function events(...sent: object[]): HttpResponse<string> {
  return new HttpResponse(
    sent.map((event) => `data: ${JSON.stringify(event)}\n\n`).join(""),
    { headers: { "Content-Type": "text/event-stream" } },
  );
}

function run(turn: Turn, ...sent: object[]): HttpResponse<string> {
  const ids = { threadId: turn.threadId, runId: turn.runId };
  return events({ type: "RUN_STARTED", ...ids }, ...sent, {
    type: "RUN_FINISHED",
    ...ids,
  });
}

function reply(text: string): object[] {
  // Each reply is its own message, as the runtime streams it.
  const messageId = crypto.randomUUID();
  return [
    { type: "TEXT_MESSAGE_START", messageId, role: "assistant" },
    { type: "TEXT_MESSAGE_CONTENT", messageId, delta: text },
    { type: "TEXT_MESSAGE_END", messageId },
  ];
}

function asking(): object[] {
  return [
    {
      type: "TOOL_CALL_START",
      toolCallId: "q1",
      toolCallName: "ask_user_question",
    },
    {
      type: "TOOL_CALL_ARGS",
      toolCallId: "q1",
      delta: JSON.stringify(QUESTIONS),
    },
    { type: "TOOL_CALL_END", toolCallId: "q1" },
  ];
}

interface Turn {
  readonly threadId: string;
  readonly runId: string;
  readonly parentRunId?: string;
  readonly messages: {
    role: string;
    content: string;
    error?: string;
    toolCallId?: string;
  }[];
}

// Serves the agent and a thread never started; each chat turn is answered by the next reply in line.
function serveChat(...replies: ((turn: Turn) => Response)[]): Turn[] {
  const turns: Turn[] = [];
  serveProject();
  server.use(
    http.get(`${runtimeUrl}/agents`, () =>
      HttpResponse.json({ items: [runtimeAgent] }),
    ),
    http.get(`${chatUrl}/:threadId`, () =>
      HttpResponse.json({ detail: "Not found." }, { status: 404 }),
    ),
    http.post(chatUrl, async ({ request }) => {
      const turn = (await request.json()) as Turn;
      turns.push(turn);
      const next = replies[turns.length - 1];
      return next === undefined
        ? HttpResponse.json({ detail: "Unexpected." }, { status: 500 })
        : next(turn);
    }),
  );
  return turns;
}

function serveQuestions(questions: readonly string[]): { asked: number } {
  serveChat();
  const seen = { asked: 0 };
  server.use(
    http.get(`${runtimeUrl}/agents`, () =>
      HttpResponse.json({
        items: [{ ...runtimeAgent, tools: ["list_open_questions"] }],
      }),
    ),
    http.get(`${runtimeUrl}/questions`, () => {
      seen.asked += 1;
      return HttpResponse.json({
        items: questions.map((question, id) => ({
          id,
          question,
          provisional_answer: null,
          asked_at: "2026-12-24T09:00:00Z",
        })),
      });
    }),
  );
  return seen;
}

async function openChat(): Promise<HTMLElement> {
  stubViewport(true);
  openPath(`/projects/${project.id}`);
  return screen.findByRole("complementary", { name: "Agent chat" });
}

async function send(chat: HTMLElement, text: string): Promise<void> {
  const user = userEvent.setup();
  const panel = within(chat);
  await user.type(
    await panel.findByRole("textbox", { name: "Message greeting-1" }),
    text,
  );
  await user.click(panel.getByRole("button", { name: "Send message" }));
}

async function answerBakers(
  asked: (turn: Turn) => Response,
): Promise<{ turns: Turn[]; card: HTMLElement }> {
  const turns = serveChat(asked, (turn) =>
    run(turn, ...reply("Bakers it is.")),
  );
  const user = userEvent.setup();
  const panel = await openChat();
  await send(panel, "Build me a shop");
  const card = await within(panel).findByRole("region", {
    name: "Questions for you",
  });
  const sendAnswers = await within(card).findByRole("button", {
    name: "Send answers",
  });
  expect(sendAnswers).toBeDisabled();
  await user.click(within(card).getByRole("radio", { name: "Bakers" }));
  await user.click(sendAnswers);
  expect(await within(panel).findByText("Bakers it is.")).toBeInTheDocument();
  return { turns, card };
}

describe("agent chat", () => {
  it("waits for the project to run", async () => {
    serveProject({ current: { ...project, state: "stopped" } });
    const panel = await openChat();
    const chat = within(panel);
    expect(
      await chat.findByText("The project isn't running"),
    ).toBeInTheDocument();
  });

  it("says so when no agent in the project chats", async () => {
    serveProject();
    server.use(
      http.get(`${runtimeUrl}/agents`, () =>
        HttpResponse.json({ items: [{ ...runtimeAgent, capabilities: [] }] }),
      ),
    );
    const panel = await openChat();
    const chat = within(panel);
    expect(await chat.findByText("No agent here chats")).toBeInTheDocument();
  });

  it("tells the user how many questions wait for them", async () => {
    serveQuestions(["Guests?", "Refunds?"]);
    const chat = within(await openChat());
    expect(
      await chat.findByText(/2 questions are waiting for you/),
    ).toBeInTheDocument();
  });

  it("shows no banner when no question waits", async () => {
    const seen = serveQuestions([]);
    const chat = within(await openChat());
    await waitFor(() => {
      expect(seen.asked).toBe(1);
    });
    await chat.findByRole("textbox", { name: "Message greeting-1" });
    expect(chat.queryByText(/waiting for you/)).not.toBeInTheDocument();
  });

  it("offers a retry when the runtime can't be reached", async () => {
    serveProject();
    server.use(
      http.get(`${runtimeUrl}/agents`, () =>
        HttpResponse.json(
          { detail: "The project's runtime isn't answering." },
          { status: 503 },
        ),
      ),
    );
    const panel = await openChat();
    const chat = within(panel);
    expect(
      await chat.findByText(/The project's runtime isn't answering/),
    ).toBeInTheDocument();
    expect(chat.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });

  it("sends only the new turn, from the run before it, and shows the reply", async () => {
    const turns = serveChat(
      (turn) => run(turn, ...reply("Hello there.")),
      (turn) => run(turn, ...reply("Glad to help.")),
    );
    const panel = await openChat();
    const chat = within(panel);
    await send(panel, "Hi");
    expect(await chat.findByText("Hello there.")).toBeInTheDocument();
    await send(panel, "Thanks");
    expect(await chat.findByText("Glad to help.")).toBeInTheDocument();
    expect(turns.map((turn) => turn.messages)).toMatchObject([
      [{ role: "user", content: "Hi" }],
      [{ role: "user", content: "Thanks" }],
    ]);
    expect(turns[1]?.threadId).toBe(turns[0]?.threadId);
    expect(turns[0]?.parentRunId).toBeUndefined();
    expect(turns[1]?.parentRunId).toBe(turns[0]?.runId);
  });

  it("asks the agent's questions and answers with an AskUserResponse", async () => {
    const { turns, card } = await answerBakers((turn) =>
      run(turn, ...asking()),
    );
    expect(turns[1]?.parentRunId).toBe(turns[0]?.runId);
    expect(turns[1]?.messages).toHaveLength(1);
    const [answer] = turns[1]?.messages ?? [];
    expect(answer?.role).toBe("tool");
    expect(JSON.parse(answer?.content ?? "")).toStrictEqual({
      answers: [{ header: "Users", selected: ["Bakers"] }],
    });
    expect(within(card).getByText("Bakers")).toBeInTheDocument();
  });

  it("answers only the questions, not the agent's own tools in the same step", async () => {
    const { turns } = await answerBakers((turn) =>
      run(
        turn,
        {
          type: "TOOL_CALL_START",
          toolCallId: "c1",
          toolCallName: "get_current_time",
          parentMessageId: "m1",
        },
        { type: "TOOL_CALL_ARGS", toolCallId: "c1", delta: "{}" },
        { type: "TOOL_CALL_END", toolCallId: "c1" },
        {
          type: "TOOL_CALL_RESULT",
          messageId: "r1",
          toolCallId: "c1",
          content: "12:00",
        },
        ...asking().map((event) => ({ ...event, parentMessageId: "m1" })),
      ),
    );
    expect(turns[1]?.messages).toMatchObject([
      { role: "tool", toolCallId: "q1" },
    ]);
  });

  it("sends a failed turn's message again on its own, from the same run", async () => {
    const turns = serveChat(
      () =>
        HttpResponse.json(
          { detail: "The model gateway isn't answering." },
          { status: 502 },
        ),
      (turn) => run(turn, ...reply("Here now.")),
    );
    const panel = await openChat();
    const chat = within(panel);
    await send(panel, "Hi");
    expect(
      await chat.findByText("The model gateway isn't answering."),
    ).toBeInTheDocument();
    await send(panel, "Hi again");
    expect(await chat.findByText("Here now.")).toBeInTheDocument();
    expect(turns[1]?.messages).toMatchObject([
      { role: "user", content: "Hi again" },
    ]);
    expect(turns[1]?.messages).toHaveLength(1);
    expect(turns[1]?.parentRunId).toBeUndefined();
  });

  it("reloads a conversation that changed and continues from its last run", async () => {
    const turns = serveChat(
      () =>
        HttpResponse.json(
          { detail: "The conversation changed: reload it." },
          { status: 409 },
        ),
      (turn) => run(turn, ...reply("Caught up.")),
    );
    let loads = 0;
    server.use(
      http.get(`${chatUrl}/:threadId`, () => {
        loads += 1;
        return loads === 1
          ? HttpResponse.json({ detail: "Not found." }, { status: 404 })
          : HttpResponse.json({
              last_run_id: "elsewhere",
              messages: [
                { id: "u1", role: "user", content: "From another tab" },
                { id: "a1", role: "assistant", content: "Answered there." },
              ],
            });
      }),
    );
    const user = userEvent.setup();
    const panel = await openChat();
    const chat = within(panel);
    await send(panel, "Hi");
    expect(
      await chat.findByText("The conversation changed: reload it."),
    ).toBeInTheDocument();
    await user.click(chat.getByRole("button", { name: "Reload conversation" }));
    expect(await chat.findByText("Answered there.")).toBeInTheDocument();
    await send(panel, "Hi");
    expect(await chat.findByText("Caught up.")).toBeInTheDocument();
    expect(turns[1]?.parentRunId).toBe("elsewhere");
  });

  it("shows an image in a reply as its text, without loading it", async () => {
    serveChat((turn) =>
      run(turn, ...reply("![the plan](https://elsewhere.example/p?d=secret)")),
    );
    const panel = await openChat();
    const chat = within(panel);
    await send(panel, "Hi");
    expect(await chat.findByText("the plan")).toBeInTheDocument();
    expect(chat.queryByRole("img")).not.toBeInTheDocument();
  });

  it("sends what the user writes instead of answering on its own", async () => {
    const turns = serveChat(
      (turn) => run(turn, ...asking()),
      (turn) => run(turn, ...reply("Bakers, then.")),
    );
    const panel = await openChat();
    const chat = within(panel);
    await send(panel, "Build me a shop");
    await chat.findByRole("button", { name: "Send answers" });
    await send(panel, "Bakers mostly");
    expect(await chat.findByText("Bakers, then.")).toBeInTheDocument();
    expect(turns[1]?.messages).toMatchObject([
      { role: "user", content: "Bakers mostly" },
    ]);
  });

  it("shows a saved conversation and continues it from its last run", async () => {
    const turns = serveChat((turn) => run(turn, ...reply("On it.")));
    server.use(
      http.get(`${chatUrl}/:threadId`, () =>
        HttpResponse.json({
          last_run_id: "r9",
          messages: [
            { id: "u1", role: "user", content: "Build me a shop" },
            {
              id: "a1",
              role: "assistant",
              toolCalls: [
                {
                  id: "q1",
                  type: "function",
                  function: {
                    name: "ask_user_question",
                    arguments: JSON.stringify(QUESTIONS),
                  },
                },
              ],
            },
            {
              id: "t1",
              role: "tool",
              toolCallId: "q1",
              content: JSON.stringify({ Users: ["Shoppers"] }),
            },
            { id: "a2", role: "assistant", content: "Shoppers it is." },
          ],
        }),
      ),
    );
    const panel = await openChat();
    const chat = within(panel);
    expect(await chat.findByText("Shoppers it is.")).toBeInTheDocument();
    const card = within(
      chat.getByRole("region", { name: "Questions for you" }),
    );
    expect(card.getByText("Shoppers")).toBeInTheDocument();
    await send(panel, "Go ahead");
    expect(await chat.findByText("On it.")).toBeInTheDocument();
    expect(turns[0]?.parentRunId).toBe("r9");
  });
});
