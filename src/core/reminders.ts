import type { TFunction } from "i18next";
import { z } from "zod";

import { apiFetch } from "./api";
import type { SystemNotification } from "./notifications";

const reminderSchema = z
  .object({
    id: z.string().min(1),
    text: z.string(),
    due_at: z.iso.datetime({ offset: true }),
    /** "fired" já venceu e espera um Ok ou um Adiar. */
    state: z.enum(["pending", "fired"]),
  })
  .transform(({ due_at, ...reminder }) => ({
    ...reminder,
    /** Em milissegundos, como o Date.now(). */
    dueAt: Date.parse(due_at),
  }));
export type Reminder = z.infer<typeof reminderSchema>;

const remindersEventSchema = z.object({ reminders: z.array(reminderSchema) });

const FIRST_WAIT = 1_000;
const MAX_WAIT = 30_000;

/** Um lembrete para daqui a dias não pode ocupar a ilha o tempo todo. */
const COUNTDOWN_WINDOW = 60 * 60 * 1_000;

function sleep(time: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    const finish = () => {
      clearTimeout(timer);
      signal.removeEventListener("abort", finish);
      resolve();
    };
    const timer = setTimeout(finish, time);
    signal.addEventListener("abort", finish);
  });
}

/** Dados de cada evento, que pode chegar dividido ou junto de outros. */
async function* readEvents(
  body: ReadableStream<Uint8Array>,
): AsyncGenerator<unknown> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) return;
      buffer += decoder.decode(value, { stream: true });
      const events = buffer.split("\n\n");
      buffer = events.pop() ?? "";
      for (const event of events) {
        if (event.startsWith("data: ")) yield JSON.parse(event.slice(6));
      }
    }
  } finally {
    reader.cancel().catch(() => {});
  }
}

/**
 * Entrega a lista inteira ao conectar e a cada mudança, reconectando até o
 * `signal` ser abortado. `EventSource` não serve: ele não envia o token.
 */
export async function watchReminders(
  onChange: (reminders: Reminder[]) => void,
  signal: AbortSignal,
): Promise<void> {
  let wait = FIRST_WAIT;
  while (!signal.aborted) {
    try {
      const response = await apiFetch("reminders/events", { signal });
      if (!response.ok || !response.body) {
        throw new Error(`Could not follow the reminders (${response.status})`);
      }
      for await (const data of readEvents(response.body)) {
        if (signal.aborted) return;
        wait = FIRST_WAIT;
        const result = remindersEventSchema.safeParse(data);
        if (result.success) onChange(result.data.reminders);
        else console.error("Invalid reminders event", result.error);
      }
    } catch (error) {
      if (signal.aborted) return;
      console.error(error);
    }
    await sleep(wait, signal);
    wait = Math.min(wait * 2, MAX_WAIT);
  }
}

async function changeReminder(path: string, method: string): Promise<void> {
  const response = await apiFetch(path, { method });
  // 404: já foi respondido ou cancelado; não há mais o que fazer.
  if (!response.ok && response.status !== 404) {
    throw new Error(`Could not change the reminder (${response.status})`);
  }
}

/** Adia um lembrete vencido; a API decide por quanto tempo (5 minutos). */
export function snoozeReminder(id: string): Promise<void> {
  return changeReminder(`reminders/${encodeURIComponent(id)}/snooze`, "POST");
}

/** Cancela um lembrete pendente ou dispensa um vencido. */
export function removeReminder(id: string): Promise<void> {
  return changeReminder(`reminders/${encodeURIComponent(id)}`, "DELETE");
}

/** Vencidos, do mais recente para o mais antigo: o de agora importa mais. */
export function dueReminders(reminders: Reminder[]): Reminder[] {
  return reminders
    .filter(({ state }) => state === "fired")
    .sort((a, b) => b.dueAt - a.dueAt);
}

/** Pendentes que vencem em até uma hora, do mais próximo para o mais distante. */
export function countdowns(reminders: Reminder[], now: number): Reminder[] {
  return reminders
    .filter(
      ({ state, dueAt }) =>
        state === "pending" && dueAt - now <= COUNTDOWN_WINDOW,
    )
    .sort((a, b) => a.dueAt - b.dueAt);
}

/** "Lembrete (14:35)"; um vencido em outro dia mostra também a data. */
export function reminderTitle(
  { dueAt, state }: Reminder,
  now: number,
  t: TFunction,
): string {
  const when = new Date(dueAt);
  const otherDay =
    state === "fired" && when.toDateString() !== new Date(now).toDateString();
  return t("reminder.title", {
    when,
    formatParams: {
      when: { timeStyle: "short", ...(otherDay && { dateStyle: "short" }) },
    },
  });
}

/** Um só aviso para todos: ao abrir, podem ser vários de uma vez. */
export function dueNotification(
  due: Reminder[],
  now: number,
  t: TFunction,
): SystemNotification {
  if (due.length === 1) {
    return { title: due[0].text, body: reminderTitle(due[0], now, t) };
  }
  return {
    title: t("reminder.many", { total: due.length }),
    body: due.map(({ text }) => text).join("\n"),
  };
}
