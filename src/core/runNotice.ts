import type { UIMessage } from "@tanstack/ai-client";
import type { TFunction } from "i18next";

import { describeParameters } from "./actions";
import { actionOutcome } from "./chat";
import { plainText } from "./markdown";
import { NESS_SOURCE, type Notice } from "./notices";

/** Uma mensagem enviada e tudo o que veio depois dela. */
export interface Run {
  messages: UIMessage[];
  isOver: boolean;
  /** Só vale depois que a resposta acaba. */
  error: string | undefined;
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
 * Um aviso só por mensagem enviada: a resposta, pronta ou com erro. Um download
 * que terminou nela faz parte dela; um que segue em segundo plano avisa depois,
 * em `downloadNotices`. É um momento, e não algo que dura: fica até a próxima
 * mensagem ou a troca de conversa.
 */
export function runNotice(
  { messages, isOver, error }: Run,
  t: TFunction,
): Notice | null {
  if (!isOver) return null;
  const downloads: { title: string; text: string }[] = [];
  /** Só o que veio depois da última ação: antes dela é "vou baixar". */
  let reply = "";

  for (const message of messages) {
    if (message.role !== "assistant") continue;
    for (const part of message.parts) {
      if (part.type === "text") reply += part.content;
      if (part.type !== "tool-call") continue;
      reply = "";
      const outcome = actionOutcome(part.output);
      if (part.name !== "download_file") continue;
      if (outcome !== "done" && outcome !== "failed") continue;
      downloads.push({
        title: t(
          outcome === "done" ? "notice.downloadDone" : "notice.downloadFailed",
        ),
        text: describeParameters(
          (part.input ?? {}) as Record<string, unknown>,
          t,
        ),
      });
    }
  }

  const notice = {
    id: `reply:${messages[0]?.id}`,
    source: NESS_SOURCE,
    kind: "reply",
  } as const;
  if (error !== undefined) {
    // O download pode ter dado certo antes do erro.
    const lines = [...downloads.map(({ title }) => title), error];
    return {
      ...notice,
      title: t("notice.replyFailed"),
      text: beginning(lines.join("\n")),
    };
  }
  if (reply.trim()) {
    return {
      ...notice,
      title: t("notice.reply"),
      text: beginning(plainText(reply)),
    };
  }
  // O modelo pode terminar no download, sem dizer mais nada.
  const last = downloads.at(-1);
  return last ? { ...notice, ...last } : null;
}
