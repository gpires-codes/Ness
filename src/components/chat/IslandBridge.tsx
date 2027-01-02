import { useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { useDownloads } from "@/components/downloads/DownloadsProvider";
import { useReminders } from "@/components/reminders/RemindersProvider";
import {
  createCardsPublisher,
  createSettingsPublisher,
  onIslandRequest,
  OPEN_APP_ACTION,
  type IslandSettings,
} from "@/core/island";
import { controlMedia, mediaCommands } from "@/core/media";
import { useSetting } from "@/core/settings/SettingsProvider";
import { showCurrentWindow } from "@/core/shell/showCurrentWindow";

import {
  ALLOW_ACTION,
  CANCEL_ACTION,
  confirmationCardId,
  countdownCardId,
  DENY_ACTION,
  DISMISS_ACTION,
  downloadsCardId,
  dueCardId,
  islandCards,
  MEDIA_CARD,
  RUNNING_ACTION_CARD,
  SNOOZE_ACTION,
  STOP_ACTION,
} from "./cards";
import { useChatSession } from "./ChatSession";
import { useMedia } from "./useMedia";

/** Configurações da ilha, com o "igual ao app" já resolvido. */
function useIslandSettings(): IslandSettings {
  const enabled = useSetting<boolean>("islandEnabled");
  const islandTheme = useSetting<IslandSettings["theme"] | "app">(
    "islandTheme",
  );
  const appTheme = useSetting<IslandSettings["theme"]>("theme");
  const language = useSetting<string>("language");
  const theme = islandTheme === "app" ? appTheme : islandTheme;

  return useMemo(
    () => ({ enabled, theme, language }),
    [enabled, theme, language],
  );
}

/**
 * Envia à ilha os cartões e as configurações, e atende o que ela pede. Não
 * desenha nada.
 */
export function IslandBridge() {
  const { t } = useTranslation();
  const {
    messages,
    isLoading,
    error,
    confirmation,
    confirm,
    runningAction,
    stop,
    sendMessage,
  } = useChatSession();
  const { due, countdowns, now, remove, snooze } = useReminders();
  const { downloads, remove: removeDownloads } = useDownloads();
  const [publishCards] = useState(createCardsPublisher);
  const [publishSettings] = useState(createSettingsPublisher);
  const settings = useIslandSettings();
  const showsMedia = useSetting<boolean>("islandMedia");
  const { media, isRecent } = useMedia(settings.enabled && showsMedia);

  // Um erro já visto no app sai da ilha, até a próxima mensagem.
  const [seenError, setSeenError] = useState<string>();
  if (isLoading && seenError !== undefined) setSeenError(undefined);
  const newError = error === seenError ? undefined : error;

  const cards = useMemo(
    () =>
      islandCards(
        { messages, isLoading, error: newError, confirmation, runningAction },
        { due, countdowns, now },
        downloads,
        { media, isRecent },
        t,
      ),
    [
      messages,
      isLoading,
      newError,
      confirmation,
      runningAction,
      due,
      countdowns,
      now,
      downloads,
      media,
      isRecent,
      t,
    ],
  );

  function runAction(card: string, action: string) {
    if (action === OPEN_APP_ACTION) {
      setSeenError(error);
      showCurrentWindow().catch(console.error);
      return;
    }
    if (card === RUNNING_ACTION_CARD) {
      if (action === STOP_ACTION && runningAction) stop();
      return;
    }
    if (card === MEDIA_CARD) {
      const command = mediaCommands.find((name) => name === action);
      if (command && media) controlMedia(media.id, command).catch(console.error);
      return;
    }
    if (card === downloadsCardId(downloads)) {
      // O cartão mostra os terminados só quando nenhum está em andamento.
      if (action === CANCEL_ACTION || action === DISMISS_ACTION) {
        void removeDownloads(...downloads.map(({ id }) => id));
      }
      return;
    }
    // Se o lembrete venceu enquanto o clique chegava, o cartão já é outro.
    const counting = countdowns.find((item) => countdownCardId(item) === card);
    if (counting) {
      if (action === CANCEL_ACTION) void remove(counting.id);
      return;
    }
    const fired = due.find((item) => dueCardId(item) === card);
    if (fired) {
      if (action === DISMISS_ACTION) void remove(fired.id);
      if (action === SNOOZE_ACTION) void snooze(fired.id);
      return;
    }
    // O pedido pode ter sido respondido enquanto o clique chegava.
    if (!confirmation || card !== confirmationCardId(confirmation)) return;
    if (action === ALLOW_ACTION) void confirm(confirmation.id, true);
    if (action === DENY_ACTION) void confirm(confirmation.id, false);
  }

  const latest = useRef({ cards, settings, sendMessage, runAction });
  useEffect(() => {
    latest.current = { cards, settings, sendMessage, runAction };
  });

  useEffect(() => {
    void publishCards(cards);
  }, [publishCards, cards]);

  useEffect(() => {
    void publishSettings(settings);
  }, [publishSettings, settings]);

  useEffect(
    () =>
      onIslandRequest((request) => {
        switch (request.type) {
          case "cards":
            void publishCards(latest.current.cards);
            break;
          case "settings":
            void publishSettings(latest.current.settings);
            break;
          case "send":
            latest.current.sendMessage(request.text);
            break;
          case "action":
            latest.current.runAction(request.card, request.action);
            break;
        }
      }),
    [publishCards, publishSettings],
  );

  return null;
}
