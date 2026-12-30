import { beforeAll, describe, expect, it } from "vitest";

import type { ChatTurn } from "@/core/chat";
import i18n from "@/core/i18n";

import type { Reminder } from "@/core/reminders";

import { islandCards } from "./cards";

beforeAll(() => i18n.changeLanguage("pt-BR"));

const NOW = new Date(2026, 0, 30, 14, 0).getTime();
const MINUTE = 60_000;

const says = (content: string): Pick<ChatTurn, "content" | "blocks"> => ({
  content,
  blocks: [{ type: "text", text: content }],
});
const question: ChatTurn = { id: "user-1", role: "user", ...says("Olá") };
const answer: ChatTurn = { id: "ness-1", role: "assistant", ...says("Oi") };
const nextQuestion: ChatTurn = { ...question, id: "user-2" };

const cardsOf = (
  conversation: Partial<Parameters<typeof islandCards>[0]>,
  reminders: Partial<Parameters<typeof islandCards>[1]> = {},
) =>
  islandCards(
    {
      messages: [],
      isLoading: false,
      error: undefined,
      confirmation: null,
      runningAction: null,
      ...conversation,
    },
    { due: [], countdowns: [], now: NOW, ...reminders },
    i18n.t,
  );

const reminder = (
  id: string,
  minutes: number,
  state: Reminder["state"] = "pending",
): Reminder => ({ id, text: `Texto ${id}`, dueAt: NOW + minutes * MINUTE, state });

describe("islandCards", () => {
  it("invites to talk before the first reply, then shows the last one", () => {
    expect(cardsOf({})).toMatchObject([
      { title: "Ness", text: "Envie uma mensagem para começar." },
    ]);

    const [card] = cardsOf({ messages: [question, answer] });
    expect(card).toMatchObject({ title: "Ness", text: "Oi", message: "ready" });
    expect(card.summary).toBeUndefined();
  });

  it("shows progress, and not the previous reply, while thinking", () => {
    const messages = [question, answer, nextQuestion];
    expect(cardsOf({ messages, isLoading: true })).toMatchObject([
      {
        title: "Pensando…",
        text: "",
        progress: "indeterminate",
        message: "busy",
      },
    ]);
  });

  it("thinks again after an action, and keeps what was said", () => {
    const steps = [
      { name: "list_windows", parameters: {}, status: "done" as const },
    ];
    const acted: ChatTurn = {
      ...answer,
      content: "x",
      blocks: [...answer.blocks, { type: "actions", steps }],
    };
    const [card] = cardsOf({ messages: [question, acted], isLoading: true });
    expect(card).toMatchObject({
      title: "Pensando…",
      text: "Oi\n\nVer janelas abertas: feito.",
      progress: "indeterminate",
    });
  });

  it("summarizes the reply with its beginning as it arrives", () => {
    const content = `\n${"palavra ".repeat(50)}`;
    const messages = [question, { ...answer, ...says(content) }];
    const [card] = cardsOf({ messages, isLoading: true });

    expect(card.text).toBe(content.trim());
    expect(card.summary).toMatch(/^palavra/);
    expect(card.summary).toHaveLength(60);
    expect(card.progress).toBeUndefined();
  });

  it("shows the reply without symbols, even the ones still open", () => {
    const messages = [question, { ...answer, ...says("## Fim\n\n- **Ana") }];
    const [card] = cardsOf({ messages, isLoading: true });
    expect(card.text).toBe("Fim\n\n• Ana");
  });

  it("shows errors only after the request ends", () => {
    const messages = [question];
    const error = "Configure a chave de API da OpenAI em Configurações.";
    expect(cardsOf({ messages, error })).toMatchObject([
      { icon: "error", title: "Algo deu errado", text: error },
    ]);
    expect(cardsOf({ messages, error, isLoading: true })).toMatchObject([
      { icon: "ness", title: "Pensando…" },
    ]);
  });

  it("puts the permission request, with the real data, before the chat", () => {
    const url = "https://ness.app";
    const confirmation = { id: "c1", name: "open_website", parameters: { url } };
    const [request, chat, ...others] = cardsOf({
      messages: [question, answer],
      isLoading: true,
      confirmation,
    });

    expect(request).toMatchObject({
      id: "confirmation:c1",
      icon: "question",
      urgent: true,
      title: "Abrir site?",
      text: url,
    });
    expect(request.actions.map((action) => action.label)).toEqual([
      "Permitir",
      "Negar",
    ]);
    expect(request.message).toBeUndefined();
    expect(chat).toMatchObject({
      id: "chat",
      title: "Esperando sua permissão",
      text: "Oi",
      message: "busy",
    });
    expect(others).toEqual([]);
  });

  it("does not show the previous reply next to a permission request", () => {
    const confirmation = { id: "c1", name: "lock", parameters: {} };
    const messages = [question, answer, nextQuestion];
    const chat = cardsOf({ messages, isLoading: true, confirmation })[1];
    expect(chat.text).toBe("");
  });

  it("puts the action in progress, which can be stopped, before the chat", () => {
    const url = "https://ness.app/a.zip";
    const runningAction = {
      name: "download_file",
      parameters: { url },
      progress: 0.425,
    };
    const messages = [question, { ...answer, ...says("Vou baixar") }];
    const cards = cardsOf({ messages, isLoading: true, runningAction });

    expect(cards).toMatchObject([
      {
        icon: "download",
        title: "Baixando o arquivo · 42%",
        summary: "42% · Baixando o arquivo",
        text: url,
        progress: 0.425,
      },
      { id: "chat", title: "Executando uma ação", text: "Vou baixar" },
    ]);
    expect(cards[0].actions).toEqual([{ id: "stop", label: "Parar" }]);

    const unmeasured = { ...runningAction, progress: null };
    const [card] = cardsOf({ isLoading: true, runningAction: unmeasured });
    expect(card.progress).toBe("indeterminate");

    const unknown = { ...runningAction, name: "constructor" };
    expect(cardsOf({ isLoading: true, runningAction: unknown })[0].icon).toBe(
      "ness",
    );
  });

  it("describes a countdown, which can be cancelled", () => {
    const [card] = cardsOf({}, { countdowns: [reminder("a", 20)] });
    expect(card).toMatchObject({
      id: "countdown:a",
      icon: "timer",
      title: "Lembrete (14:20)",
      summary: "Texto a",
      text: "Texto a",
      until: NOW + 20 * MINUTE,
      actions: [{ id: "cancel", label: "Cancelar" }],
    });
    expect(card.urgent).toBeUndefined();
  });

  it("describes a due reminder, with the date if it is from another day", () => {
    const due = [reminder("a", -1, "fired"), reminder("b", -24 * 60, "fired")];
    const [today, yesterday] = cardsOf({}, { due });
    expect(today).toMatchObject({
      id: "due:a",
      icon: "alarm",
      urgent: true,
      title: "Lembrete (13:59)",
      actions: [
        { id: "dismiss", label: "Ok" },
        { id: "snooze", label: "Adiar 5 min" },
      ],
    });
    expect(today.until).toBeUndefined();
    expect(yesterday.title).toBe("Lembrete (29/01/2026, 14:00)");
  });

  it("orders everything by importance", () => {
    const reminders = {
      due: [reminder("a", -1, "fired")],
      countdowns: [reminder("b", 1), reminder("c", 2)],
    };
    const ids = (conversation: Parameters<typeof cardsOf>[0]) =>
      cardsOf(conversation, reminders).map((card) => card.id);
    const confirmation = { id: "1", name: "x", parameters: {} };
    const runningAction = { name: "x", parameters: {}, progress: null };

    expect(ids({ isLoading: true, confirmation, runningAction })).toEqual([
      "confirmation:1",
      "due:a",
      "running-action",
      "chat",
      "countdown:b",
      "countdown:c",
    ]);
    const idle = ["due:a", "countdown:b", "countdown:c", "chat"];
    expect(ids({})).toEqual(idle);
    expect(ids({ error: "falhou" })).toEqual([
      "due:a",
      "chat",
      "countdown:b",
      "countdown:c",
    ]);
  });

  it("shows at most three reminders, due ones first", () => {
    const list = (state: Reminder["state"]) =>
      ["1", "2", "3", "4"].map((id) => reminder(id, 1, state));
    const ids = (due: Reminder[]) =>
      cardsOf({}, { due, countdowns: list("pending") }).map(({ id }) => id);

    expect(ids([])).toEqual(["countdown:1", "countdown:2", "countdown:3", "chat"]);
    expect(ids(list("fired").slice(0, 2))).toEqual([
      "due:1",
      "due:2",
      "countdown:1",
      "chat",
    ]);
    expect(ids(list("fired"))).toEqual(["due:1", "due:2", "due:3", "chat"]);
  });

  it("has its texts in every language", () => {
    for (const language of ["pt-BR", "en"]) {
      for (const key of [
        "island.error",
        "island.openApp",
        "island.send",
        "island.thinking",
        "island.waiting",
        "island.acting",
        "chat.stop",
        "actions.download_file",
        "confirmation.title",
        "confirmation.allow",
        "confirmation.deny",
        "actions.open_website",
        "actions.create_reminder",
        "actions.list_reminders",
        "actions.cancel_reminder",
        "reminder.title",
        "reminder.many",
        "reminder.ok",
        "reminder.snooze",
        "reminder.cancel",
        "reminder.changeError",
      ]) {
        expect(i18n.exists(key, { lng: language, fallbackLng: [] })).toBe(true);
      }
    }
  });
});
