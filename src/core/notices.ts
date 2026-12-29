import type { TFunction } from "i18next";

import type { SystemNotification } from "./notifications";
import { NO_SOUND, type Tone } from "./sounds";

/**
 * Central de notificações: uma parte só decide como avisar. Quem avisa manda
 * apenas dados e não escolhe som nem notificação.
 */
export const NESS_SOURCE = "ness";

interface NoticeContent {
  /** O mesmo enquanto o aviso durar; um novo avisa de novo. */
  id: string;
  title: string;
  text: string;
}

export type Notice = NoticeContent &
  (
    | { kind: "reminder" | "download" | "reply"; source: string }
    /** Só da própria Ness: outra origem poderia imitar um pedido de verdade. */
    | { kind: "permission"; source: typeof NESS_SOURCE }
  );
export type NoticeKind = Notice["kind"];

/** O que a pessoa escolheu para um tipo de aviso. */
export interface AlertSettings {
  sound: string;
  /** Mostrar também uma notificação do Windows. */
  notification: boolean;
}

export type NoticeSettings = Record<NoticeKind, AlertSettings>;

/** Se este tipo de aviso está ligado, de um jeito ou de outro. */
export function isAlertOn({ sound, notification }: AlertSettings): boolean {
  return sound !== NO_SOUND || notification;
}

/** Para onde a pessoa está olhando. */
export interface Focus {
  windowFocused: boolean;
  /** A janela principal está na página do chat, e não nas Configurações. */
  chatPage: boolean;
  islandOpen: boolean;
}

export interface Alert {
  /** null: a Ness não toca nada. */
  sound: string | null;
  notification: boolean;
}

/** `playing` é o tipo do aviso que está tocando agora. */
export function decideAlert(
  kind: NoticeKind,
  { windowFocused, chatPage, islandOpen }: Focus,
  settings: AlertSettings,
  playing: NoticeKind | null,
): Alert {
  const isReminder = kind === "reminder";
  const seen = islandOpen || (windowFocused && chatPage);
  // Um lembrete avisa sempre: quem o criou pode nem estar olhando para a tela.
  if (seen && !isReminder) return { sound: null, notification: false };

  const wouldCutReminder = playing === "reminder" && !isReminder;
  const quiet = settings.sound === NO_SOUND || wouldCutReminder;
  return {
    sound: quiet ? null : settings.sound,
    notification: settings.notification,
  };
}

function toneOf(kind: NoticeKind): Tone {
  return kind === "reminder" ? "reminder" : "notification";
}

/**
 * Os lembretes ficam juntos, porque ao abrir a Ness podem ser vários de uma
 * vez. Vêm primeiro, para os outros já encontrarem o som deles.
 */
function groupNews(news: Notice[]): Notice[][] {
  const reminders = news.filter(({ kind }) => kind === "reminder");
  const others = news.filter(({ kind }) => kind !== "reminder");
  return [
    ...(reminders.length > 0 ? [reminders] : []),
    ...others.map((notice) => [notice]),
  ];
}

/** A resposta já conta como foi o download: os dois juntos avisariam em dobro. */
function withoutRepeated(news: Notice[], settings: NoticeSettings): Notice[] {
  const replied = news.some(({ kind }) => kind === "reply");
  if (!replied || !isAlertOn(settings.reply)) return news;
  return news.filter(({ kind }) => kind !== "download");
}

function describeGroup(group: Notice[], t: TFunction): SystemNotification {
  if (group.length === 1) return { title: group[0].title, body: group[0].text };
  return {
    title: t("reminder.many", { total: group.length }),
    body: group.map(({ title }) => title).join("\n"),
  };
}

/** O que a central precisa do sistema; os testes usam um de mentira. */
export interface NoticeSystem {
  focus: () => Promise<Focus>;
  /** Devolve false se a notificação é que precisa ser ouvida. */
  playSound: (sound: string, tone: Tone) => Promise<boolean>;
  stopSound: () => Promise<void>;
  isSoundPlaying: () => Promise<boolean>;
  notify: (notification: SystemNotification, tone?: Tone) => void;
}

export interface NoticeCenter {
  /** Recebe sempre a lista inteira dos avisos ativos. */
  update: (
    notices: Notice[],
    settings: NoticeSettings,
    t: TFunction,
  ) => void;
}

/**
 * Compara cada lista com a anterior: um aviso novo avisa uma vez, e um que saiu
 * para o som que ele mesmo começou.
 */
export function createNoticeCenter(system: NoticeSystem): NoticeCenter {
  let active = new Set<string>();
  /** O último som, que pode já ter terminado, e os avisos que o começaram. */
  let started: { kind: NoticeKind; ids: string[] } | null = null;
  // Uma tarefa por vez: parar não pode passar na frente de um som que ainda
  // está abrindo o arquivo.
  let queue = Promise.resolve();

  function enqueue(task: () => Promise<void>) {
    queue = queue.then(task).catch(console.error);
  }

  async function stopAnswered() {
    if (!started || started.ids.every((id) => active.has(id))) return;
    started = null;
    await system.stopSound();
  }

  async function raise(
    group: Notice[],
    settings: AlertSettings,
    t: TFunction,
  ) {
    const { kind } = group[0];
    const focus = await system.focus();
    const isPlaying = started !== null && (await system.isSoundPlaying());
    // A pessoa pode ter respondido enquanto isso.
    const waiting = group.filter(({ id }) => active.has(id));
    if (waiting.length === 0) return;

    const alert = decideAlert(
      kind,
      focus,
      settings,
      isPlaying && started ? started.kind : null,
    );
    let heard = true;
    if (alert.sound !== null) {
      heard = await system.playSound(alert.sound, toneOf(kind));
      started = heard ? { kind, ids: waiting.map(({ id }) => id) } : null;
    }
    if (alert.notification) {
      system.notify(
        describeGroup(waiting, t),
        heard ? undefined : toneOf(kind),
      );
    }
  }

  return {
    update(notices, settings, t) {
      const previous = active;
      active = new Set(notices.map(({ id }) => id));
      const news = notices.filter(({ id }) => !previous.has(id));
      if ([...previous].some((id) => !active.has(id))) enqueue(stopAnswered);
      for (const group of groupNews(withoutRepeated(news, settings))) {
        enqueue(() => raise(group, settings[group[0].kind], t));
      }
    },
  };
}
