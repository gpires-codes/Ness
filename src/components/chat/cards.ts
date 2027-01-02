import type { TFunction } from "i18next";

import {
  actionIcon,
  describeConfirmation,
  describeRunningAction,
  type Confirmation,
  type RunningAction,
} from "@/core/actions";
import { shouldShowThinkingLoader, type ChatTurn } from "@/core/chat";
import { downloadStatus, type Download } from "@/core/downloads";
import { CHAT_CARD, OPEN_APP_ACTION, type Card } from "@/core/island";
import type { Media, MediaCommand } from "@/core/media";
import { reminderTitle, type Reminder } from "@/core/reminders";
import { chatStatus, plainTurn, shortReply } from "@/core/turns";

export const ALLOW_ACTION = "allow";
export const DENY_ACTION = "deny";
export const STOP_ACTION = "stop";
export const DISMISS_ACTION = "dismiss";
export const SNOOZE_ACTION = "snooze";
export const CANCEL_ACTION = "cancel";

/** Um só cartão: as ações de uma resposta são executadas uma de cada vez. */
export const RUNNING_ACTION_CARD = "running-action";

export const MEDIA_CARD = "media";

/** A ilha mostra só o começo da pergunta. */
const QUESTION_LENGTH = 300;

/** A ilha recolhida corta o resto; assim ela não mede o texto inteiro. */
const SUMMARY_LENGTH = 60;

/** Mais do que isso, e os pontinhos ficariam sobre o título. O de downloads conta. */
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

const isRunning = ({ state }: Download) => state === "running";

/**
 * Um cartão só para todos. Muda de id quando o último termina: para a ilha, é
 * uma novidade, e um "Cancelar" atrasado não vale para ele.
 */
export function downloadsCardId(downloads: Download[]): string {
  return downloads.some(isRunning)
    ? "downloads"
    : `downloads-ended:${downloads.at(-1)?.id}`;
}

function downloadsCard(downloads: Download[], t: TFunction): Card {
  const running = downloads.filter(isRunning);
  const shown = running.length > 0 ? running : downloads;
  const isOnlyOne = shown.length === 1;
  const card = {
    id: downloadsCardId(downloads),
    text: isOnlyOne
      ? shown[0].name
      : shown
          .map((item) => `${item.name}: ${downloadStatus(item, t)}`)
          .join("\n"),
  };

  if (running.length === 0) {
    return {
      ...card,
      icon: shown.some(({ state }) => state === "failed")
        ? "error"
        : "download",
      title: isOnlyOne
        ? downloadStatus(shown[0], t)
        : t("download.manyEnded", { total: shown.length }),
      actions: [
        { id: DISMISS_ACTION, label: t("download.dismiss"), primary: true },
      ],
    };
  }

  // Sem o tamanho de um deles, não há como medir o conjunto.
  const isMeasured = running.every(({ progress }) => progress !== null);
  const progress = isMeasured
    ? running.reduce((sum, item) => sum + (item.progress ?? 0), 0) /
      running.length
    : null;
  return {
    ...card,
    icon: "download",
    title: isOnlyOne
      ? downloadStatus(shown[0], t)
      : t("download.manyRunning", { total: running.length }),
    progress: progress ?? "indeterminate",
    actions: [
      // Com vários, "Cancelar" não diria qual: cada um tem o seu no app.
      isOnlyOne && downloads.length === 1
        ? { id: CANCEL_ACTION, label: t("download.cancel") }
        : { id: OPEN_APP_ACTION, label: t("island.openApp") },
    ],
  };
}

function chatCard(conversation: Conversation, t: TFunction): Card {
  const { messages, isLoading, error, confirmation, runningAction } =
    conversation;
  /** Nada chegou ainda: a última resposta é a da pergunta anterior. */
  const noReply = shouldShowThinkingLoader(messages, isLoading);
  const last = messages
    .filter((message) => message.role === "assistant")
    .at(-1);
  const question = messages.filter(({ role }) => role === "user").at(-1);
  const card: Card = {
    id: CHAT_CARD,
    icon: "ness",
    title: "Ness",
    text: "",
    chat: (question || last) && {
      question: question?.content.trim().slice(0, QUESTION_LENGTH) ?? "",
      reply: last && !noReply ? shortReply(last, isLoading, t) : [],
    },
    actions: [{ id: OPEN_APP_ACTION, label: t("island.openApp") }],
    message: isLoading ? "busy" : "ready",
  };

  if (confirmation || runningAction) {
    return {
      ...card,
      title: confirmation ? t("island.waiting") : t("island.acting"),
    };
  }
  if (chatStatus(conversation)?.type === "thinking") {
    return {
      ...card,
      title: t("island.thinking"),
      progress: "indeterminate",
    };
  }
  if (isLoading) {
    const reply = last ? plainTurn(last, true, t) : "";
    return { ...card, summary: reply.trimStart().slice(0, SUMMARY_LENGTH) };
  }
  if (error) {
    return {
      ...card,
      icon: "error",
      title: t("island.error"),
      text: error,
      chat: undefined,
    };
  }
  return { ...card, text: card.chat ? "" : t("chat.empty") };
}

/** O campo de mensagem também fica aqui: com música, é este que abre primeiro. */
function mediaCard(
  { program, title, artist, cover, state, canGoBack, canSkip }: Media,
  isLoading: boolean,
  t: TFunction,
): Card {
  const isPlaying = state === "playing";
  const button = (command: MediaCommand, disabled = false) => ({
    id: command,
    icon: command,
    label: t(`media.${command}`),
    disabled,
  });
  return {
    id: MEDIA_CARD,
    icon: "sound",
    title: program,
    // Alguns sites e programas não dizem o nome do que toca.
    summary: title || program,
    text: "",
    media: { title: title || program, artist, cover, isPlaying },
    actions: [
      button("previous", !canGoBack),
      button(isPlaying ? "pause" : "play"),
      button("next", !canSkip),
    ],
    message: isLoading ? "busy" : "ready",
  };
}

/** Tudo o que a ilha mostra, do mais para o menos importante. */
export function islandCards(
  conversation: Conversation,
  { due, countdowns, now }: Reminders,
  downloads: Download[],
  { media, isRecent }: { media: Media | null; isRecent: boolean },
  t: TFunction,
): Card[] {
  const { confirmation, runningAction, isLoading, error } = conversation;
  const chat = chatCard(conversation, t);
  const mediaCards = media ? [mediaCard(media, isLoading, t)] : [];
  const downloadCards =
    downloads.length > 0 ? [downloadsCard(downloads, t)] : [];
  const reminderLimit = MAX_REMINDER_CARDS - downloadCards.length;
  const dueCards = due
    .slice(0, reminderLimit)
    .map((reminder) => dueCard(reminder, now, t));
  const countdownCards = countdowns
    .slice(0, reminderLimit - dueCards.length)
    .map((reminder) => countdownCard(reminder, now, t));

  return [
    ...(confirmation ? [confirmationCard(confirmation, t)] : []),
    ...dueCards,
    // A conversa espera a ação terminar, então a ação é a novidade.
    ...(runningAction ? [runningActionCard(runningAction, t)] : []),
    // Parada, a conversa dá lugar ao que está correndo.
    ...(isLoading || error
      ? [chat, ...countdownCards, ...downloadCards, ...mediaCards]
      : isRecent
        ? [...countdownCards, ...downloadCards, ...mediaCards, chat]
        : [...countdownCards, ...downloadCards, chat, ...mediaCards]),
  ];
}
