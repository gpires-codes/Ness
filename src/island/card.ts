import type { TFunction } from "i18next";

import type { IslandState } from "@/core/island";

export interface CardAction {
  id: string;
  label: string;
}

/**
 * Conteúdo da ilha. Só dados, sem componentes nem funções, para que as
 * extensões possam enviar os seus cartões por eventos.
 */
export interface Card {
  icon: "ness" | "error";
  title: string;
  /** Texto curto para a ilha recolhida; sem ele, aparece o título. */
  summary?: string;
  text: string;
  /** De 0 a 1, ou "indeterminate" quando não dá para medir. */
  progress?: number | "indeterminate";
  actions: CardAction[];
}

export const OPEN_APP_ACTION = "open-app";

/** A ilha recolhida corta o resto; assim ela não mede o texto inteiro. */
const SUMMARY_LENGTH = 60;

/** Cartão da conversa com a Ness. */
export function chatCard(state: IslandState, t: TFunction): Card {
  const card: Card = {
    icon: "ness",
    title: "Ness",
    text: "",
    actions: [{ id: OPEN_APP_ACTION, label: t("island.openApp") }],
  };

  switch (state.status) {
    case "idle":
      return { ...card, text: state.reply || t("chat.empty") };
    case "thinking":
      return {
        ...card,
        title: t("island.thinking"),
        progress: "indeterminate",
      };
    case "responding":
      return {
        ...card,
        summary: state.reply.trimStart().slice(0, SUMMARY_LENGTH),
        text: state.reply,
      };
    case "error":
      return {
        ...card,
        icon: "error",
        title: t("island.error"),
        text: state.message,
      };
  }
}
