import { useEffect, useMemo, useState } from "react";
import { useRouter } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { useChatSession } from "@/components/chat/ChatSession";
import { useReminders } from "@/components/reminders/RemindersProvider";
import { confirmationNotice } from "@/core/actions";
import { isIslandOpen } from "@/core/island";
import {
  createNoticeCenter,
  type AlertSettings,
  type NoticeKind,
} from "@/core/notices";
import { notify, onNotificationClick } from "@/core/notifications";
import { reminderNotice } from "@/core/reminders";
import { useSetting } from "@/core/settings/SettingsProvider";
import { showCurrentWindow } from "@/core/shell/showCurrentWindow";
import { isSoundPlaying, playSound, stopSound } from "@/core/sounds";

/** Como a pessoa quer ser avisada de cada tipo. */
function useAlertSettings(): Record<NoticeKind, AlertSettings> {
  const reminderSound = useSetting<string>("reminderSound");
  const reminderNotification = useSetting<boolean>("reminderNotification");
  const permissionSound = useSetting<string>("permissionSound");
  const permissionNotification = useSetting<boolean>("permissionNotification");
  return useMemo(
    () => ({
      reminder: { sound: reminderSound, notification: reminderNotification },
      permission: {
        sound: permissionSound,
        notification: permissionNotification,
      },
    }),
    [
      reminderSound,
      reminderNotification,
      permissionSound,
      permissionNotification,
    ],
  );
}

/** Junta os avisos ativos e os entrega à central. Não desenha nada. */
export function Notifications() {
  const { t } = useTranslation();
  const router = useRouter();
  const { confirmation } = useChatSession();
  const { due, now } = useReminders();
  const settings = useAlertSettings();
  const [center] = useState(() =>
    createNoticeCenter({
      focus: async () => ({
        // O `isFocused` do Tauri dá false no Windows quando o foco está na
        // página, que é onde ele sempre fica.
        windowFocused: document.hasFocus(),
        chatPage: router.state.location.pathname === "/",
        islandOpen: await isIslandOpen(),
      }),
      playSound,
      stopSound,
      isSoundPlaying,
      notify,
    }),
  );

  const notices = useMemo(
    () => [
      ...due.map((reminder) => reminderNotice(reminder, now, t)),
      ...(confirmation ? [confirmationNotice(confirmation, t)] : []),
    ],
    [due, now, confirmation, t],
  );

  useEffect(() => {
    center.update(notices, settings, t);
  }, [center, notices, settings, t]);

  useEffect(
    () =>
      onNotificationClick(() => {
        // Só o chat mostra o lembrete ou o pedido que avisou.
        void router.navigate({ to: "/" });
        showCurrentWindow().catch(console.error);
      }),
    [router],
  );

  return null;
}
