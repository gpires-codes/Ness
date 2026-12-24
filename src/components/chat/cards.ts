import type { TFunction } from "i18next";

import { shouldShowThinkingLoader, type ChatTurn } from "@/core/chat";
import { describeConfirmation, type Confirmation } from "@/core/confirmation";
import { CHAT_CARD, OPEN_APP_ACTION, type Card } from "@/core/island";

export const ALLOW_ACTION = "allow";
export const DENY_ACTION = "deny";

/** A ilha recolhida corta o resto; assim ela não mede o texto inteiro. */
const SUMMARY_LENGTH = 60;

interface Conversation {
  messages: ChatTurn[];
  isLoading: boolean;
  error: string | undefined;
  confirmation: Confirmation | null;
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

function chatCard(
  { messages, isLoading, error, confirmation }: Conversation,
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

  if (confirmation) {
    // Durante a espera, a última resposta pode ser a da pergunta anterior.
    return { ...card, title: t("island.waiting"), text: thinking ? "" : reply };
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
  const { confirmation } = conversation;
  const chat = chatCard(conversation, t);
  return confirmation ? [confirmationCard(confirmation, t), chat] : [chat];
}
