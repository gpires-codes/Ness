import { ChatClient } from "@tanstack/ai-client";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiFetch, apiFetchUrl } from "./api";
import {
  actionOutcome,
  answerConfirmation,
  CONFIRMATION_EVENT,
  createChatConnection,
  getModels,
  resolveSelectedModel,
  shouldShowThinkingLoader,
  toIslandState,
  type ChatModel,
  type ChatTurn,
} from "./chat";

vi.mock("./api", () => ({
  apiFetch: vi.fn(),
  apiFetchUrl: vi.fn(),
}));

const mockedApiFetch = vi.mocked(apiFetch);

describe("resolveSelectedModel", () => {
  const models: ChatModel[] = [
    {
      id: "openai:gpt-4o",
      label: "GPT-4o",
      provider: "openai",
      capabilities: ["chat"],
    },
    {
      id: "anthropic:claude",
      label: "Claude",
      provider: "anthropic",
      capabilities: ["chat"],
    },
  ];

  it("keeps the saved model when it is still available", () => {
    expect(resolveSelectedModel(models, "anthropic:claude")).toBe(
      "anthropic:claude",
    );
  });

  it("falls back to the first model when the saved choice is unavailable", () => {
    expect(resolveSelectedModel(models, "removed:model")).toBe("openai:gpt-4o");
    expect(resolveSelectedModel([], "anthropic:claude")).toBe("");
  });
});

describe("shouldShowThinkingLoader", () => {
  it("shows while waiting for the current assistant response", () => {
    expect(
      shouldShowThinkingLoader(
        [
          { id: "user-1", role: "user", content: "Olá" },
          { id: "assistant-1", role: "assistant", content: "Oi" },
          { id: "user-2", role: "user", content: "Tudo bem?" },
        ],
        true,
      ),
    ).toBe(true);
  });

  it("hides after the current assistant response starts and when idle", () => {
    const messages = [
      { id: "user-1", role: "user", content: "Olá" },
      { id: "assistant-1", role: "assistant", content: "Oi" },
    ] as const;

    expect(shouldShowThinkingLoader([...messages], true)).toBe(false);
    expect(
      shouldShowThinkingLoader(
        [{ id: "user-2", role: "user", content: "Tudo bem?" }],
        false,
      ),
    ).toBe(false);
  });
});

describe("toIslandState", () => {
  const conversation: ChatTurn[] = [
    { id: "user-1", role: "user", content: "Olá" },
    { id: "assistant-1", role: "assistant", content: "Oi" },
  ];
  const nextQuestion: ChatTurn = {
    id: "user-2",
    role: "user",
    content: "Tudo bem?",
  };

  it("is idle with the last reply, if there is one", () => {
    expect(toIslandState([], false, undefined, null)).toEqual({
      status: "idle",
      reply: "",
    });
    expect(toIslandState(conversation, false, undefined, null)).toEqual({
      status: "idle",
      reply: "Oi",
    });
  });

  it("does not show the previous reply while waiting for the next one", () => {
    expect(
      toIslandState([...conversation, nextQuestion], true, undefined, null),
    ).toEqual({ status: "thinking" });
  });

  it("shows the reply as it arrives", () => {
    expect(
      toIslandState(
        [
          ...conversation,
          nextQuestion,
          { id: "assistant-2", role: "assistant", content: "Tudo" },
        ],
        true,
        undefined,
        null,
      ),
    ).toEqual({ status: "responding", reply: "Tudo" });
  });

  it("shows errors only after the request ends", () => {
    expect(toIslandState(conversation, false, "Sem chave", null)).toEqual({
      status: "error",
      message: "Sem chave",
    });
    expect(
      toIslandState([...conversation, nextQuestion], true, "Sem chave", null),
    ).toEqual({ status: "thinking" });
  });

  it("puts a confirmation above everything else", () => {
    const confirmation = { id: "1", name: "open_website", parameters: {} };
    expect(toIslandState(conversation, true, "Erro", confirmation)).toEqual({
      status: "confirming",
      confirmation,
    });
  });
});

describe("actions in a reply", () => {
  /** Mesma sequência que a API envia; ver routes/chat.py. */
  const events = [
    { type: "RUN_STARTED", threadId: "thread-1", runId: "run-1" },
    { type: "TEXT_MESSAGE_START", messageId: "m1", role: "assistant" },
    { type: "TEXT_MESSAGE_CONTENT", messageId: "m1", delta: "Vou abrir" },
    { type: "TEXT_MESSAGE_END", messageId: "m1" },
    {
      type: "CUSTOM",
      name: CONFIRMATION_EVENT,
      value: { id: "c1", name: "open_website", parameters: { url: "x" } },
    },
    { type: "TOOL_CALL_START", toolCallId: "t1", toolCallName: "open_website" },
    { type: "TOOL_CALL_ARGS", toolCallId: "t1", delta: '{"url":"x"}' },
    { type: "TOOL_CALL_END", toolCallId: "t1" },
    {
      type: "TOOL_CALL_RESULT",
      toolCallId: "t1",
      messageId: "r1",
      content: '{"outcome":"done"}',
    },
    { type: "TEXT_MESSAGE_START", messageId: "m2", role: "assistant" },
    { type: "TEXT_MESSAGE_CONTENT", messageId: "m2", delta: "Pronto" },
    { type: "TEXT_MESSAGE_END", messageId: "m2" },
    { type: "RUN_FINISHED", threadId: "thread-1", runId: "run-1" },
  ];
  const reply = (list: object[]) =>
    new Response(
      list.map((event) => `data: ${JSON.stringify(event)}\n\n`).join(""),
      { headers: { "Content-Type": "text/event-stream" } },
    );

  /** `list` é a resposta da API; devolve o estado da conversa no fim. */
  async function send(list: object[]) {
    vi.mocked(apiFetchUrl).mockReset();
    vi.mocked(apiFetchUrl).mockImplementation(async () => reply(list));
    const onCustomEvent = vi.fn();
    const client = new ChatClient({
      threadId: "thread-1",
      connection: createChatConnection("http://127.0.0.1:8000/chat", () => ""),
      onCustomEvent,
    });
    await client.sendMessage("Abre o site");
    const parts = client.getMessages().flatMap((message) => message.parts);
    return { client, onCustomEvent, parts };
  }

  it("asks for confirmation, then shows what happened", async () => {
    const { onCustomEvent, parts } = await send(events);

    expect(onCustomEvent.mock.calls[0].slice(0, 2)).toEqual([
      CONFIRMATION_EVENT,
      { id: "c1", name: "open_website", parameters: { url: "x" } },
    ]);
    const action = parts.find((part) => part.type === "tool-call");
    expect(actionOutcome(action?.output)).toBe("done");
    expect(
      parts.flatMap((part) => (part.type === "text" ? [part.content] : [])),
    ).toEqual(["Abre o site", "Vou abrir", "Pronto"]);
  });

  it("does not send the conversation again by itself", async () => {
    // Uma ação sem texto depois é o caso em que o TanStack continuaria sozinho.
    const withoutReply = events.filter(
      (event) => !("messageId" in event && event.messageId === "m2"),
    );
    const { client } = await send(withoutReply);
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(apiFetchUrl).toHaveBeenCalledTimes(1);

    await client.sendMessage("Obrigado");
    expect(apiFetchUrl).toHaveBeenCalledTimes(2);
    expect(client.getError()).toBeUndefined();
  });

  it("does not know the outcome of an unfinished action", () => {
    expect(actionOutcome(undefined)).toBeNull();
    expect(actionOutcome({ outcome: "outro" })).toBeNull();
  });
});

describe("answerConfirmation", () => {
  it("sends the answer and ignores a request that is already over", async () => {
    mockedApiFetch.mockReset();
    mockedApiFetch.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await answerConfirmation("c1", false);
    expect(mockedApiFetch).toHaveBeenCalledWith(
      "chat/confirmations/c1",
      expect.objectContaining({ method: "POST", body: '{"approved":false}' }),
    );

    mockedApiFetch.mockResolvedValueOnce(new Response("{}", { status: 404 }));
    await expect(answerConfirmation("c1", true)).resolves.toBeUndefined();

    mockedApiFetch.mockResolvedValueOnce(new Response("{}", { status: 500 }));
    await expect(answerConfirmation("c1", true)).rejects.toThrow("500");
  });
});

describe("chat request errors", () => {
  async function sendAndGetError(): Promise<string | undefined> {
    const client = new ChatClient({
      threadId: "thread-1",
      connection: createChatConnection(
        "http://127.0.0.1:8000/chat",
        () => "fallback",
      ),
    });
    await client.sendMessage("Oi");
    return client.getError()?.message;
  }

  it("shows the detail sent by the API", async () => {
    vi.mocked(apiFetchUrl).mockResolvedValue(
      new Response(JSON.stringify({ detail: "Configure a chave" }), {
        status: 409,
      }),
    );
    expect(await sendAndGetError()).toBe("Configure a chave");
  });

  it("uses the fallback when the API is unreachable", async () => {
    vi.mocked(apiFetchUrl).mockRejectedValue(new TypeError("Failed to fetch"));
    expect(await sendAndGetError()).toBe("fallback");
  });
});

describe("getModels", () => {
  beforeEach(() => {
    mockedApiFetch.mockReset();
  });

  it("returns models that support the requested capability", async () => {
    mockedApiFetch.mockResolvedValue(
      new Response(
        JSON.stringify([
          {
            id: "openai:gpt-4o",
            label: "GPT-4o",
            provider: "openai",
            capabilities: ["chat"],
          },
        ]),
        { status: 200 },
      ),
    );

    await expect(getModels("chat")).resolves.toEqual([
      {
        id: "openai:gpt-4o",
        label: "GPT-4o",
        provider: "openai",
        capabilities: ["chat"],
      },
    ]);
    expect(mockedApiFetch).toHaveBeenCalledWith("chat/models?capability=chat");
  });

  it("rejects a catalog containing a model without the requested capability", async () => {
    mockedApiFetch.mockResolvedValue(
      new Response(
        JSON.stringify([
          {
            id: "whisper:large",
            label: "Whisper Large",
            provider: "whisper",
            capabilities: ["stt"],
          },
        ]),
        { status: 200 },
      ),
    );

    await expect(getModels("chat")).rejects.toThrow(
      "The API returned an invalid model catalog",
    );
  });
});
