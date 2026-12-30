import type { UIMessage } from "@tanstack/ai-client";
import type { TFunction } from "i18next";

import {
  actionParameters,
  CONTROLLING,
  describePastAction,
  type RunningAction,
} from "./actions";
import {
  actionOutcome,
  type ActionStep,
  type ChatTurn,
  type TurnBlock,
} from "./chat";
import { wasInterrupted } from "./conversations";

/** Uma ação logo depois de outra entra no mesmo bloco. */
function addStep(blocks: TurnBlock[], step: ActionStep): TurnBlock[] {
  const last = blocks.at(-1);
  return last?.type === "actions"
    ? [...blocks.slice(0, -1), { ...last, steps: [...last.steps, step] }]
    : [...blocks, { type: "actions", steps: [step] }];
}

/** O que a tela mostra de uma mensagem, ou null se ela não aparece. */
export function toChatTurn(message: UIMessage, t: TFunction): ChatTurn | null {
  if (message.role !== "user" && message.role !== "assistant") return null;
  const content: string[] = [];
  let blocks: TurnBlock[] = [];

  for (const part of message.parts) {
    if (part.type === "text") {
      content.push(part.content);
      // Alguns modelos mandam só uma quebra de linha antes de uma ação.
      if (part.content.trim()) {
        blocks = [...blocks, { type: "text", text: part.content }];
      }
    } else if (part.type === "tool-call") {
      const outcome = actionOutcome(part.output);
      if (!outcome) continue;
      const { name, input } = part;
      content.push(
        t(`chat.action.${outcome}`, {
          action: describePastAction(name, input, t),
        }),
      );
      const parameters = actionParameters(input);
      blocks = addStep(blocks, { name, parameters, status: outcome });
    }
  }

  return {
    id: message.id,
    role: message.role,
    interrupted: wasInterrupted(message),
    content: content.filter(Boolean).join("\n\n"),
    blocks,
  };
}

/** Junta a ação em andamento: ela só entra na conversa depois de terminar. */
export function withRunningAction(
  blocks: TurnBlock[],
  action: RunningAction | null,
): TurnBlock[] {
  // Entre um clique e outro ainda não há um passo para mostrar.
  if (!action || action.name === CONTROLLING.name) return blocks;
  return addStep(blocks, { ...action, status: "running" });
}
