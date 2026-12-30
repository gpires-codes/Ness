import type { UIMessage } from "@tanstack/ai-client";
import type { TFunction } from "i18next";

import {
  actionParameters,
  CONTROLLING,
  describePastAction,
  type Confirmation,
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

/** O que não deu certo entre várias ações, ou "". */
export function stepProblems(steps: ActionStep[], t: TFunction): string {
  const total = (...statuses: ActionStep["status"][]) =>
    steps.filter(({ status }) => statuses.includes(status)).length;
  const failed = total("failed", "unavailable");
  const denied = total("denied");
  return [
    failed > 0 && t("chat.stepsFailed", { total: failed }),
    denied > 0 && t("chat.stepsDenied", { total: denied }),
  ]
    .filter(Boolean)
    .join(" · ");
}

/** A resposta para a ilha: textos em Markdown, e cada grupo de ações em uma linha. */
export function shortReply(
  { blocks }: ChatTurn,
  isWriting: boolean,
  t: TFunction,
): { type: "text" | "note"; text: string }[] {
  return blocks.map((block, index) => {
    if (block.type === "text") {
      const isLast = isWriting && index === blocks.length - 1;
      const text = isLast ? completeMarkdown(block.text) : block.text;
      return { type: "text", text };
    }
    const { steps } = block;
    const text =
      steps.length === 1
        ? describeStep(steps[0], t)
        : [t("chat.steps", { total: steps.length }), stepProblems(steps, t)]
            .filter(Boolean)
            .join(" · ");
    return { type: "note", text };
  });
}

/** O que a Ness está fazendo agora. */
export type ChatStatus =
  | { type: "thinking" | "writing" | "waiting" }
  | { type: "acting"; action: RunningAction };

/** O mesmo para a conversa e para a ilha; null se ela não está respondendo. */
export function chatStatus({
  messages,
  isLoading,
  confirmation,
  runningAction,
}: {
  messages: ChatTurn[];
  isLoading: boolean;
  confirmation: Confirmation | null;
  runningAction: RunningAction | null;
}): ChatStatus | null {
  if (!isLoading) return null;
  if (confirmation) return { type: "waiting" };
  // Entre um clique e outro, ela ainda escolhe o próximo passo.
  if (runningAction && runningAction.name !== CONTROLLING.name) {
    return { type: "acting", action: runningAction };
  }
  const last = messages.at(-1);
  const isWriting =
    last?.role === "assistant" && last.blocks.at(-1)?.type === "text";
  return { type: isWriting ? "writing" : "thinking" };
}
