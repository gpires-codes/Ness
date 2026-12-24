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
    const signaled = updatePanel(expanded, cards("request", "chat"));
    expect(shownCard(signaled).id).toBe("chat");
    expect(news(signaled)).toEqual(["request"]);

    const seen = updatePanel(signaled, { type: "show", card: "request" });
    expect(shownCard(seen).id).toBe("request");
    expect(news(seen)).toEqual([]);

    const back = updatePanel(seen, { type: "show", card: "chat" });
    expect(news(updatePanel(back, cards("request", "chat")))).toEqual([]);
  });

  it("does not replace an answered request with one not yet noticed", () => {
    const panel = run(
      cards("request-1", "chat"),
      { type: "expand" },
      cards("request-2", "chat"),
    );
    expect(shownCard(panel).id).toBe("chat");
    expect(news(panel)).toEqual(["request-2"]);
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
