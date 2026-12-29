import { describe, expect, it } from "vitest";

import type { Card } from "@/core/island";

import {
  initialPanel,
  isNew,
  shownCard,
  updatePanel,
  type Panel,
  type PanelEvent,
} from "./panel";

const card = (id: string): Card => ({
  id,
  icon: "ness",
  urgent: id.startsWith("request") || id.startsWith("due"),
  title: id,
  text: "",
  actions: [],
});
const cards = (...ids: string[]): PanelEvent => ({
  type: "cards",
  cards: ids.map(card),
});
const run = (...events: PanelEvent[]) =>
  events.reduce(updatePanel, initialPanel);
const news = (panel: Panel) =>
  panel.cards.filter((other) => isNew(panel, other)).map((other) => other.id);

describe("updatePanel", () => {
  it("shows the most important card while collapsed, without expanding", () => {
    const panel = run(cards("chat"), cards("request", "chat"));
    expect(shownCard(panel).id).toBe("request");
    expect(panel.open).toBeNull();
    expect(news(panel)).toEqual([]);
  });

  it("expands on the most important card, with nothing new", () => {
    const panel = run(cards("request", "chat"), { type: "expand" });
    expect(shownCard(panel).id).toBe("request");
    expect(news(panel)).toEqual([]);
  });

  it("keeps the card being read and only signals the new one", () => {
    const expanded = run(cards("chat"), { type: "expand" });
    const signaled = updatePanel(expanded, cards("chat", "task"));
    expect(shownCard(signaled).id).toBe("chat");
    expect(news(signaled)).toEqual(["task"]);

    const seen = updatePanel(signaled, { type: "show", card: "task" });
    expect(shownCard(seen).id).toBe("task");
    expect(news(seen)).toEqual([]);
  });

  it("changes to a new permission request, but only once", () => {
    const asked = run(
      cards("chat"),
      { type: "expand" },
      cards("request", "chat"),
    );
    expect(shownCard(asked).id).toBe("request");
    expect(news(asked)).toEqual([]);

    // Quem voltou para a conversa não é levado de novo ao mesmo pedido.
    const back = updatePanel(asked, { type: "show", card: "chat" });
    expect(shownCard(updatePanel(back, cards("request", "chat"))).id).toBe(
      "chat",
    );
  });

  it("shows a reminder that fires while its countdown is being read", () => {
    const reading = run(
      cards("countdown", "chat"),
      { type: "expand" },
      { type: "show", card: "chat" },
    );
    expect(shownCard(updatePanel(reading, cards("due", "chat"))).id).toBe(
      "due",
    );
  });

  it("does not replace a request being read with another one", () => {
    const reading = run(cards("request-1", "chat"), { type: "expand" });
    const both = updatePanel(reading, cards("request-2", "request-1", "chat"));
    expect(shownCard(both).id).toBe("request-1");
    expect(news(both)).toEqual(["request-2"]);

    const answered = updatePanel(both, cards("request-2", "chat"));
    expect(shownCard(answered).id).toBe("request-2");
    expect(shownCard(updatePanel(answered, cards("chat"))).id).toBe("chat");
  });

  it("shows what is left when the card being read ends", () => {
    const panel = run(cards("a"), { type: "expand" }, cards("b"));
    expect(shownCard(panel).id).toBe("b");
    expect(news(panel)).toEqual([]);
    // Depois disso, a ordem nova não troca o cartão em leitura.
    expect(shownCard(updatePanel(panel, cards("c", "b"))).id).toBe("b");
  });

  it("goes back to the most important card after collapsing", () => {
    const panel = run(
      cards("request", "chat"),
      { type: "expand" },
      { type: "show", card: "chat" },
      { type: "collapse" },
    );
    expect(shownCard(panel).id).toBe("request");
  });

  it("ignores a click on a card that is already gone", () => {
    const panel = run(cards("chat"), { type: "expand" });
    expect(updatePanel(panel, { type: "show", card: "x" })).toBe(panel);
  });
});
