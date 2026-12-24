import { CHAT_CARD, type Card } from "@/core/island";

/**
 * O que a ilha mostra. Aberta, ela só troca de cartão sozinha para um pedido
 * de permissão, que está esperando a pessoa; os outros apenas avisam.
 */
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
      const { shown, known } = open;
      const current = event.cards.find((card) => card.id === shown);
      const request = event.cards.find(
        (card) => card.icon === "question" && !known.includes(card.id),
      );
      // Um pedido em leitura não dá lugar a outro.
      const next =
        current?.icon === "question"
          ? current
          : (request ?? current ?? event.cards[0]);
      const stillHere = known.filter((id) =>
        event.cards.some((card) => card.id === id),
      );
      return {
        cards: event.cards,
        open: { shown: next.id, known: [...stillHere, next.id] },
      };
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
