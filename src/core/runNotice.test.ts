import type { UIMessage } from "@tanstack/ai-client";
import { beforeAll, expect, it } from "vitest";

import i18n from "./i18n";
import { runNotice, type Run } from "./runNotice";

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

const notice = (messages: UIMessage[], state: Partial<Run> = {}) =>
  runNotice(
    {
      isOver: true,
      error: undefined,
      ...state,
      messages: [question, ...messages],
    },
    i18n.t,
  );

it("tells the reply only when it ends", () => {
  const messages = [text("a", "Oi")];
  expect(notice(messages, { isOver: false })).toBeNull();
  expect(notice([text("a", " ")])).toBeNull();
  expect(notice(messages)).toMatchObject({
    id: "reply:question",
    kind: "reply",
    title: "A Ness respondeu",
    text: "Oi",
  });
});

it("tells a download and the reply after it only once", () => {
  const messages = [text("a", "Vou baixar."), action("1", "done")];
  expect(notice(messages, { isOver: false })).toBeNull();
  expect(notice([...messages, text("b", "Baixei.")])).toMatchObject({
    title: "A Ness respondeu",
    text: "Baixei.",
  });
});

it("tells how the download ended if nothing was said after it", () => {
  const before = text("a", "Vou baixar.");
  expect(notice([before, action("1", "done")])).toMatchObject({
    title: "Download concluído",
    text: "https://example.com/a.zip",
  });
  expect(notice([before, action("1", "failed")])).toMatchObject({
    title: "O download falhou",
  });
  for (const other of [
    action("1"),
    action("1", "denied"),
    // Segue em segundo plano, e avisa quando terminar.
    action("1", "started"),
    action("1", "done", "open_website"),
  ]) {
    expect(notice([before, other])).toBeNull();
  }
});

it("tells why the reply failed, even before it started", () => {
  const error = "Sem internet.";
  const failure = { title: "A resposta falhou", text: error };
  expect(notice([], { error })).toMatchObject(failure);
  expect(notice([text("a", "Oi")], { error })).toMatchObject(failure);
  expect(notice([action("1", "done")], { error })).toMatchObject({
    text: `Download concluído\n${error}`,
  });
  // O erro anterior ainda aparece no começo do envio seguinte.
  expect(notice([], { error, isOver: false })).toBeNull();
});

it("shows only the beginning of a long reply, without splitting emojis", () => {
  const [short, long] = ["🎂".repeat(200), "🎂".repeat(201)].map(
    (content) => notice([text("a", content)])?.text,
  );
  expect(short).toBe("🎂".repeat(200));
  expect(long).toBe(`${"🎂".repeat(200)}…`);
});
