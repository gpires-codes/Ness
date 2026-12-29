import type { UIMessage } from "@tanstack/ai-client";
import { beforeAll, expect, it } from "vitest";

import i18n from "./i18n";
import { runNotices, type Run } from "./runNotices";

beforeAll(async () => {
  await i18n.changeLanguage("pt-BR");
});

const text = (id: string, content: string): UIMessage => ({
  id,
  role: "assistant",
  parts: [{ type: "text", content }],
});
const action = (id: string, outcome?: string, name = "download_file") =>
  ({
    id,
    role: "assistant",
    parts: [
      {
        type: "tool-call",
        id,
        name,
        arguments: "",
        state: "complete",
        input: { url: "https://example.com/a.zip" },
        ...(outcome && { output: { outcome } }),
      },
    ],
  }) as UIMessage;
const question: UIMessage = {
  id: "question",
  role: "user",
  parts: [{ type: "text", content: "baixa" }],
};

function notices(
  messages: UIMessage[],
  state: Partial<Run> = {},
  replyAlerts = false,
) {
  const run = { isOver: true, error: undefined, ...state };
  return runNotices(
    { ...run, messages: [question, ...messages] },
    replyAlerts,
    i18n.t,
  );
}
const ids = (...args: Parameters<typeof notices>) =>
  notices(...args).map(({ id }) => id);

it("tells how each download ended", () => {
  expect(notices([action("1", "done"), action("2", "failed")])).toMatchObject([
    { title: "Download concluído", text: "https://example.com/a.zip" },
    { title: "O download falhou", kind: "download" },
  ]);
});

it("skips what is running, was denied or is not a download", () => {
  expect(
    ids([
      action("1"),
      action("2", "denied"),
      action("3", "done", "open_website"),
    ]),
  ).toEqual([]);
});

it("tells the reply only when it ends", () => {
  const messages = [text("a", "Oi")];
  expect(ids(messages, { isOver: false })).toEqual([]);
  expect(ids([text("a", " ")])).toEqual([]);
  expect(ids(messages)).toEqual(["reply:a"]);
});

it("ignores what was said before the action", () => {
  const messages = [text("a", "Vou baixar."), action("1", "done")];
  expect(ids(messages)).toEqual(["download:1"]);
  const [, reply] = notices([...messages, text("b", "Baixei.")]);
  expect(reply).toMatchObject({ id: "reply:b", text: "Baixei." });
});

it("holds the download until the reply only if the reply alerts", () => {
  const messages = [action("1", "done"), text("b", "Bai")];
  const loading = { isOver: false };
  expect(ids(messages, loading, false)).toEqual(["download:1"]);
  expect(ids(messages, loading, true)).toEqual([]);
});

it("tells why the reply failed, even before it started", () => {
  const error = "Sem internet.";
  const failure = { id: "reply-error:question", title: "A resposta falhou" };
  expect(notices([], { error })).toMatchObject([{ ...failure, text: error }]);
  expect(notices([text("a", "Oi")], { error })).toMatchObject([failure]);
  // O erro anterior ainda aparece no começo do envio seguinte.
  expect(notices([], { error, isOver: false })).toEqual([]);
});

it("tells in the failure how the download before it went", () => {
  const [download, failure] = notices([action("1", "done")], { error: "Caiu." });
  expect(download.kind).toBe("download");
  expect(failure).toMatchObject({
    kind: "reply",
    text: "Download concluído\nCaiu.",
  });
});

it("shows only the beginning of a long reply, without splitting emojis", () => {
  const [short, long] = ["🎂".repeat(200), "🎂".repeat(201)].map(
    (content) => notices([text("a", content)])[0].text,
  );
  expect(short).toBe("🎂".repeat(200));
  expect(long).toBe(`${"🎂".repeat(200)}…`);
});
