import { beforeAll, describe, expect, it } from "vitest";

import i18n from "@/core/i18n";

import { chatCard } from "./card";

beforeAll(() => i18n.changeLanguage("pt-BR"));

describe("chatCard", () => {
  it("invites to talk before the first reply, then shows the last one", () => {
    expect(chatCard({ status: "idle", reply: "" }, i18n.t)).toMatchObject({
      title: "Ness",
      text: "Envie uma mensagem para começar.",
    });

    const card = chatCard({ status: "idle", reply: "Oi" }, i18n.t);
    expect(card).toMatchObject({ title: "Ness", text: "Oi" });
    expect(card.summary).toBeUndefined();
  });

  it("shows progress while thinking", () => {
    expect(chatCard({ status: "thinking" }, i18n.t)).toMatchObject({
      title: "Pensando…",
      progress: "indeterminate",
    });
  });

  it("summarizes the reply with its beginning", () => {
    const reply = `\n${"palavra ".repeat(50)}`;
    const card = chatCard({ status: "responding", reply }, i18n.t);

    expect(card.text).toBe(reply);
    expect(card.summary).toMatch(/^palavra/);
    expect(card.summary).toHaveLength(60);
    expect(card.progress).toBeUndefined();
  });

  it("keeps the error notice short and the details in the text", () => {
    const message = "Configure a chave de API da OpenAI em Configurações.";
    expect(chatCard({ status: "error", message }, i18n.t)).toMatchObject({
      icon: "error",
      title: "Algo deu errado",
      text: message,
    });
  });

  it("asks for permission with the real data and the two answers", () => {
    const url = "https://ness.app";
    const confirmation = { id: "c1", name: "open_website", parameters: { url } };
    const card = chatCard({ status: "confirming", confirmation }, i18n.t);

    expect(card).toMatchObject({
      id: "confirmation:c1",
      icon: "question",
      title: "Abrir site?",
      text: url,
    });
    expect(card.actions.map((action) => action.label)).toEqual([
      "Permitir",
      "Negar",
    ]);
  });

  it("has its texts in every language", async () => {
    for (const language of ["pt-BR", "en"]) {
      for (const key of [
        "island.error",
        "island.openApp",
        "island.send",
        "island.thinking",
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
