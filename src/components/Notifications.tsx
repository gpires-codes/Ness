import { useEffect, useMemo, useState } from "react";
import { useRouter } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { useChatSession } from "@/components/chat/ChatSession";
import { useReminders } from "@/components/reminders/RemindersProvider";
import { confirmationNotice } from "@/core/actions";
import { isIslandOpen } from "@/core/island";
import {
  createNoticeCenter,
  isAlertOn,
  type AlertSettings,
  type NoticeKind,
  type NoticeSettings,
} from "@/core/notices";
import { notify, onNotificationClick } from "@/core/notifications";
import { reminderNotice } from "@/core/reminders";
import { runNotices } from "@/core/runNotices";
import { useSettings } from "@/core/settings/SettingsProvider";
import { showCurrentWindow } from "@/core/shell/showCurrentWindow";
import { isSoundPlaying, playSound, stopSound } from "@/core/sounds";

/** Como a pessoa quer ser avisada de cada tipo. */
function useAlertSettings(): NoticeSettings {
  const { values } = useSettings();
  return useMemo(() => {
    const read = (kind: NoticeKind): AlertSettings => ({
      sound: values[`${kind}Sound`] as string,
      notification: values[`${kind}Notification`] as boolean,
    });
    return {
      reminder: read("reminder"),
      permission: read("permission"),
      download: read("download"),
      reply: read("reply"),
    };
  }, [values]);
}

/** Junta os avisos ativos e os entrega à central. Não desenha nada. */
export function Notifications() {
  const { t } = useTranslation();
  const router = useRouter();
  const { confirmation, run, isAnonymous } = useChatSession();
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

  const replyAlerts = isAlertOn(settings.reply);
  const notices = useMemo(() => {
    const conversation = [
      ...(confirmation ? [confirmationNotice(confirmation, t)] : []),
      ...(run ? runNotices(run, replyAlerts, t) : []),
    ];
    return [
      ...due.map((reminder) => reminderNotice(reminder, now, t)),
      // O Windows guarda as notificações, e a conversa anônima não fica em
      // lugar nenhum.
      ...conversation.map((notice) =>
        isAnonymous ? { ...notice, text: t("chat.anonymous") } : notice,
      ),
    ];
  }, [due, now, confirmation, run, replyAlerts, isAnonymous, t]);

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
