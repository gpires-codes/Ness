import type { TFunction } from "i18next";
import { z } from "zod";

import { NESS_SOURCE, type Notice } from "./notices";

/** Pedido de permissão para uma ação da Ness. */
export const confirmationSchema = z.object({
  id: z.string().min(1),
  name: z.string().min(1),
  parameters: z.record(z.string(), z.unknown()),
  /** A Ness leu um arquivo, e o endereço não veio da pessoa. */
  mayLeak: z.boolean().optional(),
});
export type Confirmation = z.infer<typeof confirmationSchema>;

/** Ação que a Ness está executando agora. */
export const runningActionSchema = z.object({
  name: z.string().min(1),
  parameters: z.record(z.string(), z.unknown()),
  /** De 0 a 1, ou null se a ação não sabe medir. */
  progress: z.number().min(0).max(1).nullable(),
});
export type RunningAction = z.infer<typeof runningActionSchema>;

export const actionIconNames = ["download", "website", "file"] as const;
export type ActionIconName = (typeof actionIconNames)[number];

const ACTION_ICONS = new Map<string, ActionIconName>([
  ["download_file", "download"],
  ["open_website", "website"],
  ["find_files", "file"],
  ["list_folder", "file"],
  ["read_file", "file"],
]);

/** O parâmetro que diz em que a ação mexeu. */
const ACTION_SUBJECTS = new Map([
  ["download_file", "url"],
  ["open_website", "url"],
  ["find_files", "words"],
  ["list_folder", "folder"],
  ["read_file", "path"],
]);
const SUBJECT_LENGTH = 200;

/** Uma ação sem ícone próprio usa o da Ness. */
export function actionIcon(name: string): ActionIconName | undefined {
  return ACTION_ICONS.get(name);
}

/** Nome da ação para o usuário; uma ação sem tradução mostra o nome interno. */
export function actionLabel(name: string, t: TFunction): string {
  return t(`actions.${name}`, { defaultValue: name });
}

/**
 * Troca caracteres invisíveis pelo código deles. Alguns invertem a ordem do
 * texto, e um endereço poderia parecer outro.
 */
function revealInvisible(text: string): string {
  return text.replace(
    /[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]/gu,
    (character) => `\\u{${character.codePointAt(0)?.toString(16)}}`,
  );
}

/**
 * O nome da ação e em que ela mexeu. Sem pedido de permissão, a linha dela na
 * conversa é o único registro do que foi feito.
 */
export function describePastAction(
  name: string,
  input: unknown,
  t: TFunction,
): string {
  const label = actionLabel(name, t);
  const parameters = z.record(z.string(), z.unknown()).safeParse(input);
  const subject = parameters.data?.[ACTION_SUBJECTS.get(name) ?? ""];
  if (typeof subject !== "string" || !subject.trim()) return label;
  const characters = Array.from(subject.trim());
  const text = characters.slice(0, SUBJECT_LENGTH).join("");
  const end = characters.length > SUBJECT_LENGTH ? "…" : "";
  return `${label} (${revealInvisible(text)}${end})`;
}

/** Os dados reais e completos: é com eles que a ação é executada. */
export function describeParameters(parameters: Record<string, unknown>): string {
  const entries = Object.entries(parameters).map(([key, value]) => [
    key,
    typeof value === "string" ? value : JSON.stringify(value),
  ]);
  const lines =
    entries.length === 1
      ? [entries[0][1]]
      : entries.map(([key, value]) => `${key}: ${value}`);

  return lines.map(revealInvisible).join("\n");
}

export function describeConfirmation(
  { name, parameters, mayLeak }: Confirmation,
  t: TFunction,
): { title: string; text: string } {
  const text = describeParameters(parameters);
  return {
    title: t("confirmation.title", { action: actionLabel(name, t) }),
    // Antes do endereço, que pode ser comprido e esconder o aviso.
    text: mayLeak ? `${t("confirmation.mayLeak")}\n\n${text}` : text,
  };
}

export function confirmationNotice(
  confirmation: Confirmation,
  t: TFunction,
): Notice {
  return {
    id: `confirmation:${confirmation.id}`,
    source: NESS_SOURCE,
    kind: "permission",
    ...describeConfirmation(confirmation, t),
  };
}

export function describeRunningAction(
  { name, parameters, progress }: RunningAction,
  t: TFunction,
): { title: string; summary: string; text: string } {
  const label = actionLabel(name, t);
  const percent = progress === null ? null : `${Math.floor(progress * 100)}%`;
  return {
    title: percent ? `${label} · ${percent}` : `${label}…`,
    // Na ilha recolhida o fim do texto é cortado, e o número importa mais.
    summary: percent ? `${percent} · ${label}` : `${label}…`,
    text: describeParameters(parameters),
  };
}
