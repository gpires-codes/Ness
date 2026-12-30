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
import { completeMarkdown, plainText } from "./markdown";

/** Uma ação logo depois de outra entra no mesmo bloco. */
function addStep(blocks: TurnBlock[], step: ActionStep): TurnBlock[] {
  const last = blocks.at(-1);
  return last?.type === "actions"
    ? [...blocks.slice(0, -1), { ...last, steps: [...last.steps, step] }]
    : [...blocks, { type: "actions", steps: [step] }];
}

/** Uma ação terminada, em uma frase. */
function describeStep(
  { name, parameters, status }: ActionStep,
  t: TFunction,
): string {
  const action = describePastAction(name, parameters, t);
  return t(`chat.action.${status}`, { action });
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
      const parameters = actionParameters(part.input);
      const step = { name: part.name, parameters, status: outcome };
      content.push(describeStep(step, t));
      blocks = addStep(blocks, step);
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

/**
 * O que a ilha mostra de uma resposta: sem formatação. As ações ficam de fora do
 * Markdown, que mudaria o nome de um arquivo como `__init__.py`.
 */
export function plainTurn(
  { blocks }: ChatTurn,
  isWriting: boolean,
  t: TFunction,
): string {
  return blocks
    .flatMap((block) =>
      block.type === "text"
        ? [plainText(isWriting ? completeMarkdown(block.text) : block.text)]
        : block.steps.map((step) => describeStep(step, t)),
    )
    .join("\n\n");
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
