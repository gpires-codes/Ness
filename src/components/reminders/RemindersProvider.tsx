import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { isTauri } from "@/core/platform";
import {
  countdowns,
  dueReminders,
  removeReminder,
  snoozeReminder,
  watchReminders,
  type Reminder,
} from "@/core/reminders";

/** De quanto em quanto tempo ver se outro lembrete entrou na última hora. */
const REFRESH_INTERVAL = 30_000;

interface RemindersSession {
  /** Vencidos, esperando um Ok ou um Adiar. */
  due: Reminder[];
  /** Os que vencem em até uma hora. */
  countdowns: Reminder[];
  /** Hora usada nas listas; não muda a cada segundo. */
  now: number;
  /** Não deu para dispensar, cancelar ou adiar. */
  failed: boolean;
  /** Cancela um pendente ou dispensa um vencido. */
  remove: (id: string) => Promise<void>;
  snooze: (id: string) => Promise<void>;
}

const RemindersCtx = createContext<RemindersSession | null>(null);

/** A dona dos lembretes é a API; aqui fica só uma cópia do que ela envia. */
export function RemindersProvider({ children }: { children: ReactNode }) {
  const [{ reminders, now }, setCurrent] = useState(() => ({
    reminders: [] as Reminder[],
    now: Date.now(),
  }));
  const [failed, setFailed] = useState(false);
  const hasReminders = reminders.length > 0;

  useEffect(() => {
    if (!isTauri) return;
    const controller = new AbortController();
    void watchReminders((reminders) => {
      setCurrent({ reminders, now: Date.now() });
      setFailed(false);
    }, controller.signal);
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!hasReminders) return;
    const timer = setInterval(
      () => setCurrent((current) => ({ ...current, now: Date.now() })),
      REFRESH_INTERVAL,
    );
    return () => clearInterval(timer);
  }, [hasReminders]);

  const lists = useMemo(
    () => ({
      due: dueReminders(reminders),
      countdowns: countdowns(reminders, now),
    }),
    [reminders, now],
  );

  /** A lista muda quando a API avisar, e não aqui. */
  async function change(request: Promise<void>) {
    setFailed(false);
    try {
      await request;
    } catch (error: unknown) {
      console.error(error);
      setFailed(true);
    }
  }

  return (
    <RemindersCtx.Provider
      value={{
        ...lists,
        now,
        failed,
        remove: (id) => change(removeReminder(id)),
        snooze: (id) => change(snoozeReminder(id)),
      }}
    >
      {children}
    </RemindersCtx.Provider>
  );
}

export function useReminders(): RemindersSession {
  const session = useContext(RemindersCtx);
  if (!session) throw new Error("useReminders fora do <RemindersProvider>");
  return session;
}
