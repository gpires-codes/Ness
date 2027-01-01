import { ShieldQuestionMark } from "lucide-react";
import { useTranslation } from "react-i18next";

import { ActionIcon } from "@/components/ActionIcon";
import { Marker, MarkerContent, MarkerIcon } from "@/components/ui/marker";
import { actionIcon, actionSubject, doingLabel } from "@/core/actions";
import type { ChatStatus } from "@/core/turns";

/** O que a Ness está fazendo agora, no fim da conversa. */
export function StatusLine({ status }: { status: ChatStatus }) {
  const { t } = useTranslation();

  if (status.type === "waiting") {
    return (
      <Marker role="status">
        <MarkerIcon>
          <ShieldQuestionMark className="text-amber-500" />
        </MarkerIcon>
        <MarkerContent>{t("island.waiting")}</MarkerContent>
      </Marker>
    );
  }

  if (status.type === "acting") {
    const { name, parameters, progress } = status.action;
    const subject = actionSubject(name, parameters, t);
    return (
      <Marker role="status">
        <MarkerIcon>
          <ActionIcon name={actionIcon(name)} />
        </MarkerIcon>
        <MarkerContent className="shrink-0 shimmer">
          {doingLabel(name, parameters, t)}
          {!subject && progress === null && "…"}
        </MarkerContent>
        {progress !== null && (
          // Fora da leitura em voz alta: ela diria cada número.
          <span aria-hidden className="shrink-0 tabular-nums">
            {Math.floor(progress * 100)}%
          </span>
        )}
        {subject && (
          <MarkerContent className="truncate" title={subject}>
            {subject}
          </MarkerContent>
        )}
      </Marker>
    );
  }

  return (
    <Marker role="status">
      <MarkerIcon className="flex items-center justify-center">
        <span className="size-2 rounded-full bg-emerald-500 motion-safe:animate-pulse" />
      </MarkerIcon>
      <MarkerContent className="shimmer">
        {t(status.type === "writing" ? "chat.writing" : "island.thinking")}
      </MarkerContent>
    </Marker>
  );
}
