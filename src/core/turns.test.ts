import type { UIMessage } from "@tanstack/ai-client";
import { beforeAll, describe, expect, it, vi } from "vitest";

import { CONTROLLING } from "./actions";
import type { ChatTurn, TurnBlock } from "./chat";
import i18n from "./i18n";
import { chatStatus, plainTurn, shortReply, toChatTurn } from "./turns";

vi.mock("./api", () => ({ apiFetch: vi.fn(), apiFetchUrl: vi.fn() }));

beforeAll(() => i18n.changeLanguage("pt-BR"));

const text = (content: string) => ({ type: "text", content });
const action = (name: string, input: unknown, outcome?: string) => ({
  type: "tool-call",
  id: name,
  name,
  input,
  output: outcome && { outcome },
});
const turn = (...parts: object[]) =>
  toChatTurn(
    { id: "m1", role: "assistant", parts } as unknown as UIMessage,
    i18n.t,
  );

describe("toChatTurn", () => {
  it("keeps texts and actions in order, with actions in a row together", () => {
    const result = turn(
      text("Vou ver."),
      action("read_file", { path: "a.txt" }, "done"),
      { type: "tool-result" },
      action("open_website", { url: "x" }, "denied"),
      text("Pronto."),
      action("see_window", { program: "Spotify" }, "failed"),
    );
    expect(result?.blocks).toEqual([
      { type: "text", text: "Vou ver." },
      {
        type: "actions",
        steps: [
          { name: "read_file", parameters: { path: "a.txt" }, status: "done" },
          { name: "open_website", parameters: { url: "x" }, status: "denied" },
        ],
      },
      { type: "text", text: "Pronto." },
      {
        type: "actions",
        steps: [
          {
            name: "see_window",
            parameters: { program: "Spotify" },
            status: "failed",
          },
        ],
      },
    ]);
    // O da ilha e do botão de copiar.
    expect(result?.content).toBe(
      "Vou ver.\n\nLer arquivo (a.txt): feito.\n\nAbrir site (x): não autorizado.\n\nPronto.\n\nLer janela (Spotify): falhou.",
    );
  });

  it("does not separate actions because of an empty text", () => {
    const result = turn(
      action("list_windows", {}, "done"),
      text("\n"),
      action("list_windows", undefined, "done"),
    );
    expect(result?.blocks).toHaveLength(1);
  });

  it("leaves out an action that never finished", () => {
    expect(turn(action("read_file", { path: "a" }))).toMatchObject({
      content: "",
      blocks: [],
    });
  });

  it("ignores messages that are not part of the conversation", () => {
    const message = { id: "s", role: "system", parts: [] } as UIMessage;
    expect(toChatTurn(message, i18n.t)).toBeNull();
  });
});

it("plainTurn formats the texts, and never the name of a file", () => {
  const result = turn(
    text("**Vou** ler."),
    action("read_file", { path: "a\\_b\\__init__.py" }, "done"),
    text("Pronto: `x"),
  );
  expect(result && plainTurn(result, true, i18n.t)).toBe(
    "Vou ler.\n\nLer arquivo (a\\_b\\__init__.py): feito.\n\nPronto: x",
  );
});

it("shortReply says a group of actions in one line, with what went wrong", () => {
  const result = turn(
    text("**Vou"),
    action("read_file", { path: "a.txt" }, "done"),
    action("read_file", { path: "b.txt" }, "failed"),
    action("open_website", { url: "x" }, "denied"),
    text("**Pronto"),
  );
  expect(result && shortReply(result, true, i18n.t)).toEqual([
    { type: "text", text: "**Vou" },
    { type: "note", text: "3 ações · 1 com falha · 1 sem permissão" },
    { type: "text", text: "**Pronto**" },
  ]);
});

describe("chatStatus", () => {
  const user: ChatTurn = { id: "u", role: "user", content: "oi", blocks: [] };
  const reply = (...blocks: TurnBlock[]): ChatTurn => ({
    id: "a",
    role: "assistant",
    content: "",
    blocks,
  });
  const written: TurnBlock = { type: "text", text: "Vou ver." };
  const acted: TurnBlock = {
    type: "actions",
    steps: [{ name: "read_file", parameters: {}, status: "done" }],
  };
  const action = { name: "read_file", parameters: {}, progress: null };
  const statusOf = (
    messages: ChatTurn[],
    more: Partial<Parameters<typeof chatStatus>[0]> = {},
  ) =>
    chatStatus({
      messages,
      isLoading: true,
      confirmation: null,
      runningAction: null,
      ...more,
    });

  it("thinks before the reply and after each action", () => {
    for (const messages of [
      [user],
      [user, reply()],
      [user, reply(acted)],
      [user, reply(written, acted)],
      [user, reply(written), user],
    ]) {
      expect(statusOf(messages)).toEqual({ type: "thinking" });
    }
    expect(statusOf([user, reply(acted, written)])).toEqual({
      type: "writing",
    });
  });

  it("says the action, or that it waits for the permission", () => {
    const messages = [user, reply(written)];
    expect(statusOf(messages, { runningAction: action })).toEqual({
      type: "acting",
      action,
    });
    const confirmation = { id: "1", name: "lock", parameters: {} };
    expect(statusOf(messages, { confirmation })).toEqual({ type: "waiting" });
  });

  it("is still thinking between one click and the next", () => {
    const more = { runningAction: CONTROLLING };
    expect(statusOf([user, reply(acted)], more)).toEqual({ type: "thinking" });
  });

  it("says nothing when there is no reply on the way", () => {
    expect(statusOf([user, reply(written)], { isLoading: false })).toBeNull();
  });
});
