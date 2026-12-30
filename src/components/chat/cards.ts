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
import { reminderTitle, type Reminder } from "@/core/reminders";
import { chatStatus, plainTurn } from "@/core/turns";

export const ALLOW_ACTION = "allow";
export const DENY_ACTION = "deny";
export const STOP_ACTION = "stop";
export const DISMISS_ACTION = "dismiss";
export const SNOOZE_ACTION = "snooze";
export const CANCEL_ACTION = "cancel";

/** Um só cartão: as ações de uma resposta são executadas uma de cada vez. */
export const RUNNING_ACTION_CARD = "running-action";

/** A ilha recolhida corta o resto; assim ela não mede o texto inteiro. */
const SUMMARY_LENGTH = 60;

/** Mais do que isso, e os pontinhos ficariam sobre o título. */
const MAX_REMINDER_CARDS = 3;

interface Conversation {
  messages: ChatTurn[];
  isLoading: boolean;
  error: string | undefined;
  confirmation: Confirmation | null;
  runningAction: RunningAction | null;
}

interface Reminders {
  /** Vencidos, o mais importante primeiro. */
  due: Reminder[];
  countdowns: Reminder[];
  now: number;
}

export const confirmationCardId = ({ id }: Confirmation) =>
  `confirmation:${id}`;
export const countdownCardId = ({ id }: Reminder) => `countdown:${id}`;
/** Outro id ao vencer: para a ilha, é uma novidade, e não o cartão já visto. */
export const dueCardId = ({ id }: Reminder) => `due:${id}`;

function confirmationCard(confirmation: Confirmation, t: TFunction): Card {
  return {
    id: confirmationCardId(confirmation),
    icon: "question",
    urgent: true,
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

function countdownCard(reminder: Reminder, now: number, t: TFunction): Card {
  return {
    id: countdownCardId(reminder),
    icon: "timer",
    title: reminderTitle(reminder, now, t),
    summary: reminder.text.slice(0, SUMMARY_LENGTH),
    text: reminder.text,
    until: reminder.dueAt,
    actions: [{ id: CANCEL_ACTION, label: t("reminder.cancel") }],
  };
}

function dueCard(reminder: Reminder, now: number, t: TFunction): Card {
  return {
    id: dueCardId(reminder),
    icon: "alarm",
    urgent: true,
    title: reminderTitle(reminder, now, t),
    summary: reminder.text.slice(0, SUMMARY_LENGTH),
    text: reminder.text,
    actions: [
      { id: DISMISS_ACTION, label: t("reminder.ok"), primary: true },
      { id: SNOOZE_ACTION, label: t("reminder.snooze") },
    ],
  };
}

function chatCard(conversation: Conversation, t: TFunction): Card {
  const { messages, isLoading, error, confirmation, runningAction } =
    conversation;
  const last = messages
    .filter((message) => message.role === "assistant")
    .at(-1);
  const reply = last ? plainTurn(last, isLoading, t) : "";
  const card: Card = {
    id: CHAT_CARD,
    icon: "ness",
    title: "Ness",
    text: reply,
    actions: [{ id: OPEN_APP_ACTION, label: t("island.openApp") }],
    message: isLoading ? "busy" : "ready",
  };
  /** Nada chegou ainda: a última resposta é a da pergunta anterior. */
  const noReply = shouldShowThinkingLoader(messages, isLoading);

  if (confirmation || runningAction) {
    return {
      ...card,
      title: confirmation ? t("island.waiting") : t("island.acting"),
      text: noReply ? "" : reply,
    };
  }
  if (chatStatus(conversation)?.type === "thinking") {
    return {
      ...card,
      title: t("island.thinking"),
      text: noReply ? "" : reply,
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

/** Tudo o que a ilha mostra, do mais para o menos importante. */
export function islandCards(
  conversation: Conversation,
  { due, countdowns, now }: Reminders,
  t: TFunction,
): Card[] {
  const { confirmation, runningAction, isLoading, error } = conversation;
  const chat = chatCard(conversation, t);
  const dueCards = due
    .slice(0, MAX_REMINDER_CARDS)
    .map((reminder) => dueCard(reminder, now, t));
  const countdownCards = countdowns
    .slice(0, MAX_REMINDER_CARDS - dueCards.length)
    .map((reminder) => countdownCard(reminder, now, t));

  return [
    ...(confirmation ? [confirmationCard(confirmation, t)] : []),
    ...dueCards,
    // A conversa espera a ação terminar, então a ação é a novidade.
    ...(runningAction ? [runningActionCard(runningAction, t)] : []),
    // Parada, a conversa dá lugar ao que está correndo.
    ...(isLoading || error
      ? [chat, ...countdownCards]
      : [...countdownCards, chat]),
  ];
}
