import type { UIMessage } from "@tanstack/ai-client";
import { beforeAll, describe, expect, it, vi } from "vitest";

import { CONTROLLING } from "./actions";
import i18n from "./i18n";
import { plainTurn, toChatTurn, withRunningAction } from "./turns";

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

describe("withRunningAction", () => {
  const running = { name: "read_file", parameters: {}, progress: null };
  const done = { name: "read_file", parameters: {}, status: "done" } as const;

  it("adds the action to the ones just before it", () => {
    const blocks = [{ type: "actions" as const, steps: [done] }];
    expect(withRunningAction(blocks, running)).toEqual([
      { type: "actions", steps: [done, { ...running, status: "running" }] },
    ]);
    // O bloco original é o da conversa, e não pode mudar.
    expect(blocks[0].steps).toHaveLength(1);
    expect(
      withRunningAction([{ type: "text", text: "Vou ver." }], running),
    ).toHaveLength(2);
  });

  it("shows nothing between one step and the next", () => {
    expect(withRunningAction([], CONTROLLING)).toEqual([]);
    expect(withRunningAction([], null)).toEqual([]);
  });
});
