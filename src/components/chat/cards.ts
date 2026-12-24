import type { TFunction } from "i18next";

import {
  actionIcon,
  describeConfirmation,
  describeRunningAction,
  type Confirmation,
  type RunningAction,
} from "@/core/actions";
import { shouldShowThinkingLoader, type ChatTurn } from "@/core/chat";
import { CHAT_CARD, OPEN_APP_ACTION, type Card } from "@/core/island";

export const ALLOW_ACTION = "allow";
export const DENY_ACTION = "deny";
export const STOP_ACTION = "stop";

/** Um só cartão: as ações de uma resposta são executadas uma de cada vez. */
export const RUNNING_ACTION_CARD = "running-action";

/** A ilha recolhida corta o resto; assim ela não mede o texto inteiro. */
const SUMMARY_LENGTH = 60;

interface Conversation {
  messages: ChatTurn[];
  isLoading: boolean;
  error: string | undefined;
  confirmation: Confirmation | null;
  runningAction: RunningAction | null;
}

export const confirmationCardId = ({ id }: Confirmation) =>
  `confirmation:${id}`;

function confirmationCard(confirmation: Confirmation, t: TFunction): Card {
  return {
    id: confirmationCardId(confirmation),
    icon: "question",
    ...describeConfirmation(confirmation, t),
    // "Negar" fica no lugar de "Abrir app": um clique atrasado não permite.
    actions: [
      { id: ALLOW_ACTION, label: t("confirmation.allow"), primary: true },
      { id: DENY_ACTION, label: t("confirmation.deny") },
    ],
  };
}

function runningActionCard(action: RunningAction, t: TFunction): Card {
  return {
    id: RUNNING_ACTION_CARD,
    icon: actionIcon(action.name) ?? "ness",
    ...describeRunningAction(action, t),
    progress: action.progress ?? "indeterminate",
    actions: [{ id: STOP_ACTION, label: t("chat.stop") }],
  };
}

function chatCard(
  { messages, isLoading, error, confirmation, runningAction }: Conversation,
  t: TFunction,
): Card {
  const reply =
    messages.filter((message) => message.role === "assistant").at(-1)
      ?.content ?? "";
  const card: Card = {
    id: CHAT_CARD,
    icon: "ness",
    title: "Ness",
    text: reply,
    actions: [{ id: OPEN_APP_ACTION, label: t("island.openApp") }],
    message: isLoading ? "busy" : "ready",
  };
  const thinking = shouldShowThinkingLoader(messages, isLoading);

  if (confirmation || runningAction) {
    return {
      ...card,
      title: confirmation ? t("island.waiting") : t("island.acting"),
      // Durante a espera, a última resposta pode ser a da pergunta anterior.
      text: thinking ? "" : reply,
    };
  }
  if (thinking) {
    return {
      ...card,
      title: t("island.thinking"),
      text: "",
      progress: "indeterminate",
    };
  }
  if (isLoading) {
    return { ...card, summary: reply.trimStart().slice(0, SUMMARY_LENGTH) };
  }
  if (error) {
    return { ...card, icon: "error", title: t("island.error"), text: error };
  }
  return { ...card, text: reply || t("chat.empty") };
}

/** Cartões da conversa com a Ness, do mais para o menos importante. */
export function chatCards(conversation: Conversation, t: TFunction): Card[] {
  const { confirmation, runningAction } = conversation;
  const cards = [chatCard(conversation, t)];
  // A conversa espera a ação terminar, então a ação é a novidade.
  if (runningAction) cards.unshift(runningActionCard(runningAction, t));
  if (confirmation) cards.unshift(confirmationCard(confirmation, t));
  return cards;
}
