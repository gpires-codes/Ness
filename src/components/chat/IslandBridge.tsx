import { useEffect, useMemo, useRef, useState } from "react";

import { toIslandState } from "@/core/chat";
import { createStatePublisher, onIslandRequest } from "@/core/island";
import { showCurrentWindow } from "@/core/shell/showCurrentWindow";

import { useChatSession } from "./ChatSession";

/** Mostra a conversa na ilha e atende o que ela pede. Não desenha nada. */
export function IslandBridge() {
  const { messages, isLoading, error, sendMessage } = useChatSession();
  const [publish] = useState(createStatePublisher);
  const state = useMemo(
    () => toIslandState(messages, isLoading, error),
    [messages, isLoading, error],
  );

  const latest = useRef({ state, sendMessage });
  useEffect(() => {
    latest.current = { state, sendMessage };
  });

  useEffect(() => {
    void publish(state);
  }, [publish, state]);

  useEffect(
    () =>
      onIslandRequest((request) => {
        switch (request.type) {
          case "state":
            void publish(latest.current.state);
            break;
          case "send":
            latest.current.sendMessage(request.text).catch(console.error);
            break;
          case "open":
            showCurrentWindow().catch(console.error);
            break;
        }
      }),
    [publish],
  );

  return null;
}
