import { CHAT_CARD, type Card } from "@/core/island";

/** O que a ilha mostra. Aberta, o cartão só muda se a pessoa trocar. */
export interface Panel {
  cards: Card[];
  /** Null quando a ilha está recolhida. */
  open: {
    /** Cartão em leitura. */
    shown: string;
    /** Os que já estavam aqui ou foram vistos; os outros são novidade. */
    known: string[];
  } | null;
}

export type PanelEvent =
  | { type: "cards"; cards: Card[] }
  | { type: "show"; card: string }
  | { type: "expand" }
  | { type: "collapse" };

export const initialPanel: Panel = {
  cards: [{ id: CHAT_CARD, icon: "ness", title: "Ness", text: "", actions: [] }],
  open: null,
};

export function updatePanel(panel: Panel, event: PanelEvent): Panel {
  const { cards, open } = panel;
  switch (event.type) {
    case "expand":
      return {
        cards,
        open: { shown: cards[0].id, known: cards.map((card) => card.id) },
      };
    case "collapse":
      return { cards, open: null };
    case "show":
      if (!open || !cards.some((card) => card.id === event.card)) return panel;
      return {
        cards,
        open: { shown: event.card, known: [...open.known, event.card] },
      };
    case "cards": {
      if (!open) return { cards: event.cards, open };
      const ids = event.cards.map((card) => card.id);
      const known = open.known.filter((id) => ids.includes(id));
      if (ids.includes(open.shown)) {
        return { cards: event.cards, open: { shown: open.shown, known } };
      }
      // O cartão em leitura acabou. Um já conhecido vem antes de um novo, para
      // um clique duplo em "Permitir" não aprovar o pedido seguinte.
      const shown = ids.find((id) => known.includes(id)) ?? ids[0];
      return { cards: event.cards, open: { shown, known: [...known, shown] } };
    }
  }
}

/** Recolhida, a ilha mostra sempre o mais importante. */
export function shownCard({ cards, open }: Panel): Card {
  return cards.find((card) => card.id === open?.shown) ?? cards[0];
}

export function isNew({ open }: Panel, card: Card): boolean {
  return open !== null && !open.known.includes(card.id);
}
