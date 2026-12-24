import { useEffect, useMemo, useRef, useState } from "react";

import { toIslandState } from "@/core/chat";
import {
  createSettingsPublisher,
  createStatePublisher,
  onIslandRequest,
  type IslandSettings,
} from "@/core/island";
import { useSetting } from "@/core/settings/SettingsProvider";
import { showCurrentWindow } from "@/core/shell/showCurrentWindow";

import { useChatSession } from "./ChatSession";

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
 * Mostra a conversa na ilha, envia as configurações dela e atende o que ela
 * pede. Não desenha nada.
 */
export function IslandBridge() {
  const { messages, isLoading, error, confirmation, confirm, sendMessage } =
    useChatSession();
  const [publishState] = useState(createStatePublisher);
  const [publishSettings] = useState(createSettingsPublisher);
  const settings = useIslandSettings();
  const state = useMemo(
    () => toIslandState(messages, isLoading, error, confirmation),
    [messages, isLoading, error, confirmation],
  );

  const latest = useRef({ state, settings, sendMessage, confirm });
  useEffect(() => {
    latest.current = { state, settings, sendMessage, confirm };
  });

  useEffect(() => {
    void publishState(state);
  }, [publishState, state]);

  useEffect(() => {
    void publishSettings(settings);
  }, [publishSettings, settings]);

  useEffect(
    () =>
      onIslandRequest((request) => {
        switch (request.type) {
          case "state":
            void publishState(latest.current.state);
            break;
          case "settings":
            void publishSettings(latest.current.settings);
            break;
          case "send":
            latest.current.sendMessage(request.text).catch(console.error);
            break;
          case "confirm":
            void latest.current.confirm(request.id, request.approved);
            break;
          case "open":
            showCurrentWindow().catch(console.error);
            break;
        }
      }),
    [publishState, publishSettings],
  );

  return null;
}
