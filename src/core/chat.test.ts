import { ChatClient } from "@tanstack/ai-client";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiFetch, apiFetchUrl } from "./api";
import {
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
    expect(toIslandState([], false, undefined)).toEqual({
      status: "idle",
      reply: "",
    });
    expect(toIslandState(conversation, false, undefined)).toEqual({
      status: "idle",
      reply: "Oi",
    });
  });

  it("does not show the previous reply while waiting for the next one", () => {
    expect(
      toIslandState([...conversation, nextQuestion], true, undefined),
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
      ),
    ).toEqual({ status: "responding", reply: "Tudo" });
  });

  it("shows errors only after the request ends", () => {
    expect(toIslandState(conversation, false, "Sem chave")).toEqual({
      status: "error",
      message: "Sem chave",
    });
    expect(
      toIslandState([...conversation, nextQuestion], true, "Sem chave"),
    ).toEqual({ status: "thinking" });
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
