import { beforeAll, describe, expect, it } from "vitest";

import type { ChatTurn } from "@/core/chat";
import i18n from "@/core/i18n";

import { chatCards } from "./cards";

beforeAll(() => i18n.changeLanguage("pt-BR"));

const question: ChatTurn = { id: "user-1", role: "user", content: "Olá" };
const answer: ChatTurn = { id: "ness-1", role: "assistant", content: "Oi" };
const nextQuestion: ChatTurn = { ...question, id: "user-2" };

const cardsOf = (conversation: Partial<Parameters<typeof chatCards>[0]>) =>
  chatCards(
    {
      messages: [],
      isLoading: false,
      error: undefined,
      confirmation: null,
      runningAction: null,
      ...conversation,
    },
    i18n.t,
  );

describe("chatCards", () => {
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

  it("summarizes the reply with its beginning as it arrives", () => {
    const content = `\n${"palavra ".repeat(50)}`;
    const messages = [question, { ...answer, content }];
    const [card] = cardsOf({ messages, isLoading: true });

    expect(card.text).toBe(content);
    expect(card.summary).toMatch(/^palavra/);
    expect(card.summary).toHaveLength(60);
    expect(card.progress).toBeUndefined();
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
    const messages = [question, { ...answer, content: "Vou baixar" }];
    const cards = cardsOf({ messages, isLoading: true, runningAction });

    expect(cards).toMatchObject([
      {
        icon: "download",
        title: "Baixar arquivo · 42%",
        summary: "42% · Baixar arquivo",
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
      ]) {
        expect(i18n.exists(key, { lng: language, fallbackLng: [] })).toBe(true);
      }
    }
  });
});
