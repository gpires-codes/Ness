import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";

import { useChatSession } from "@/components/chat/ChatSession";
import { useReminders } from "@/components/reminders/RemindersProvider";
import { describeConfirmation } from "@/core/actions";
import { notify, onNotificationClick } from "@/core/notifications";
import { dueNotification, type Reminder } from "@/core/reminders";
import { useSetting } from "@/core/settings/SettingsProvider";
import { isCurrentWindowHidden } from "@/core/shell/isCurrentWindowHidden";
import { showCurrentWindow } from "@/core/shell/showCurrentWindow";
import { playReminderSound, stopSound } from "@/core/sounds";

/** Um lembrete adiado muda de horário, e avisa de novo. */
const noticeKey = ({ id, dueAt }: Reminder) => `${id}@${dueAt}`;

/** Avisa pelo sistema o que não pode esperar a pessoa olhar. Não desenha nada. */
export function Notifications() {
  const { t } = useTranslation();
  const { confirmation } = useChatSession();
  const { due, now } = useReminders();
  const islandEnabled = useSetting<boolean>("islandEnabled");
  const reminderSound = useSetting<string>("reminderSound");
  const notifiedReminders = useRef(new Set<string>());
  const notifiedConfirmation = useRef<string>(undefined);

  useEffect(
    () =>
      onNotificationClick(() => void showCurrentWindow().catch(console.error)),
    [],
  );

  useEffect(() => {
    const notified = notifiedReminders.current;
    const current = new Set(due.map(noticeKey));
    notifiedReminders.current = current;

    const news = due.filter((reminder) => !notified.has(noticeKey(reminder)));
    if (news.length === 0) {
      // Quem respondeu a um lembrete já ouviu.
      if ([...notified].some((key) => !current.has(key))) stopSound();
      return;
    }
    // O som novo já interrompe o anterior.
    void playReminderSound(reminderSound).then((silent) =>
      notify(dueNotification(news, now, t), { silent }),
    );
  }, [due, now, reminderSound, t]);

  useEffect(() => {
    if (!confirmation || notifiedConfirmation.current === confirmation.id) {
      return;
    }
    notifiedConfirmation.current = confirmation.id;
    // A ilha ou a janela já mostram o pedido.
    if (islandEnabled) return;
    isCurrentWindowHidden()
      .then((hidden) => {
        if (!hidden) return;
        const { title, text } = describeConfirmation(confirmation, t);
        notify({ title, body: text });
      })
      .catch(console.error);
  }, [confirmation, islandEnabled, t]);

  return null;
}
