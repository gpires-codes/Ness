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

  it("has its texts in every language", async () => {
    for (const language of ["pt-BR", "en"]) {
      for (const key of ["error", "openApp", "send", "thinking"]) {
        expect(
          i18n.exists(`island.${key}`, { lng: language, fallbackLng: [] }),
        ).toBe(true);
      }
    }
  });
});
