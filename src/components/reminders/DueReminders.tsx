import type { MouseEvent } from "react";
import { AlarmClock } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { reminderTitle } from "@/core/reminders";

import { useReminders } from "./RemindersProvider";

/** Lembretes vencidos na janela do app; a ilha pode estar desligada. */
export function DueReminders() {
  const { t } = useTranslation();
  const { due, now, failed, remove, snooze } = useReminders();

  /** O 2º clique de um clique duplo cairia no lembrete seguinte. */
  const once = (run: () => void) => (event: MouseEvent) => {
    if (event.detail <= 1) run();
  };

  return (
    <>
      {due.length > 0 && (
        <section
          role="alert"
          className="glass app-scrollbar mb-3 max-h-48 shrink-0 overflow-y-auto rounded-lg px-3 text-sm"
        >
          <ul className="divide-y divide-border">
            {due.map((reminder) => (
              <li key={reminder.id} className="flex items-center gap-3 py-3">
                <AlarmClock
                  aria-hidden
                  className="size-4 shrink-0 text-amber-500"
                />
                <div className="min-w-0 flex-1">
                  <p className="font-medium break-words whitespace-pre-wrap">
                    {reminder.text}
                  </p>
                  <p className="text-muted-foreground">
                    {reminderTitle(reminder, now, t)}
                  </p>
                </div>
                <Button size="sm" onClick={once(() => void remove(reminder.id))}>
                  {t("reminder.ok")}
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={once(() => void snooze(reminder.id))}
                >
                  {t("reminder.snooze")}
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}
      {failed && (
        <p className="mb-3 text-sm text-destructive" role="alert">
          {t("reminder.changeError")}
        </p>
      )}
    </>
  );
}
