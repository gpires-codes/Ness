import type { TFunction } from "i18next";
import { z } from "zod";

import { apiFetch } from "./api";
import { watchEvents } from "./events";
import { NESS_SOURCE, type Notice } from "./notices";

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

/** Um lembrete para daqui a dias não pode ocupar a ilha o tempo todo. */
const COUNTDOWN_WINDOW = 60 * 60 * 1_000;

/** Entrega a lista inteira ao conectar e a cada mudança. */
export function watchReminders(
  onChange: (reminders: Reminder[]) => void,
  signal: AbortSignal,
): Promise<void> {
  const receive = (data: unknown) => {
    const result = remindersEventSchema.safeParse(data);
    if (result.success) onChange(result.data.reminders);
    else console.error("Invalid reminders event", result.error);
  };
  return watchEvents("reminders/events", receive, signal);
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

/** Um lembrete adiado muda de horário, e por isso avisa de novo. */
export function reminderNotice(
  reminder: Reminder,
  now: number,
  t: TFunction,
): Notice {
  return {
    id: `reminder:${reminder.id}@${reminder.dueAt}`,
    source: NESS_SOURCE,
    kind: "reminder",
    title: reminder.text,
    text: reminderTitle(reminder, now, t),
  };
}
