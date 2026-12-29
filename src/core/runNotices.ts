import type { UIMessage } from "@tanstack/ai-client";
import type { TFunction } from "i18next";

import { describeParameters } from "./actions";
import { actionOutcome } from "./chat";
import { NESS_SOURCE, type Notice } from "./notices";

/** Uma mensagem enviada e tudo o que veio depois dela. */
export interface Run {
  messages: UIMessage[];
  isLoading: boolean;
  failed: boolean;
}

/** O Windows corta o resto. */
const TEXT_LENGTH = 200;

function beginning(text: string): string {
  // Pelo caractere inteiro: um emoji cortado ao meio vira um símbolo estranho.
  const characters = Array.from(text.trim());
  if (characters.length <= TEXT_LENGTH) return characters.join("");
  return `${characters.slice(0, TEXT_LENGTH).join("").trimEnd()}…`;
}

/**
 * Downloads que terminaram e a resposta pronta. São momentos, e não algo que
 * dura: ficam na lista até a próxima mensagem ou a troca de conversa.
 */
export function runNotices(
  { messages, isLoading, failed }: Run,
  /** O aviso da resposta está ligado, e os downloads esperam por ela. */
  replyAlerts: boolean,
  t: TFunction,
): Notice[] {
  const downloads: Notice[] = [];
  /** Só o que veio depois da última ação: antes dela é "vou baixar". */
  let reply = "";
  let replyId = "";

  for (const message of messages) {
    if (message.role !== "assistant") continue;
    for (const part of message.parts) {
      if (part.type === "text") {
        reply += part.content;
        replyId = message.id;
      } else if (part.type === "tool-call") {
        reply = "";
        const outcome = actionOutcome(part.output);
        if (part.name !== "download_file") continue;
        if (outcome !== "done" && outcome !== "failed") continue;
        downloads.push({
          id: `download:${part.id}`,
          source: NESS_SOURCE,
          kind: "download",
          title: t(
            outcome === "done" ? "notice.downloadDone" : "notice.downloadFailed",
          ),
          text: describeParameters(
            (part.input ?? {}) as Record<string, unknown>,
          ),
        });
      }
    }
  }

  if (isLoading) return replyAlerts ? [] : downloads;
  if (failed || !reply.trim()) return downloads;
  return [
    ...downloads,
    {
      id: `reply:${replyId}`,
      source: NESS_SOURCE,
      kind: "reply",
      title: t("notice.reply"),
      text: beginning(reply),
    },
  ];
}
