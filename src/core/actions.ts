import type { TFunction } from "i18next";
import { z } from "zod";

import { NESS_SOURCE, type Notice } from "./notices";

/** Pedido de permissão para uma ação da Ness. */
export const confirmationSchema = z.object({
  id: z.string().min(1),
  name: z.string().min(1),
  parameters: z.record(z.string(), z.unknown()),
  /** A Ness leu um arquivo ou site, e o endereço não veio da pessoa. */
  mayLeak: z.boolean().optional(),
  /** Um aparelho da rede da pessoa, que ela não citou. */
  isLocal: z.boolean().optional(),
  /** Em quantos arquivos a resposta mexeria, se for este o motivo. */
  manyFiles: z.number().nullish(),
  /** Pergunta em qualquer nível de autonomia, porque pode não ter volta. */
  highRisk: z.boolean().optional(),
  /** O programa que a ação controla. */
  program: z.string().nullish(),
  /** A permissão vale para o programa até o fim da conversa. */
  wholeConversation: z.boolean().optional(),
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

export const actionIconNames = [
  "download",
  "website",
  "file",
  "app",
  "window",
  "sound",
  "control",
] as const;
export type ActionIconName = (typeof actionIconNames)[number];

const ACTION_ICONS = new Map<string, ActionIconName>([
  ["download_file", "download"],
  ["list_downloads", "download"],
  ["cancel_download", "download"],
  ["open_website", "website"],
  ["search_web", "website"],
  ["read_website", "website"],
  ["find_files", "file"],
  ["list_folder", "file"],
  ["read_file", "file"],
  ["create_folder", "file"],
  ["move_files", "file"],
  ["rename_file", "file"],
  ["move_to_recycle_bin", "file"],
  ["undo_file_changes", "file"],
  ["open_app", "app"],
  ["open_file", "file"],
  ["list_windows", "window"],
  ["change_window", "window"],
  ["change_volume", "sound"],
  ["control_music", "sound"],
  ["see_window", "window"],
  ["click_item", "control"],
  ["type_text", "control"],
  ["press_key", "control"],
  ["scroll_window", "control"],
  ["control_screen", "control"],
]);

/** Entre um clique e outro, enquanto o modelo escolhe o próximo passo. */
export const CONTROLLING: RunningAction = {
  name: "control_screen",
  parameters: {},
  progress: null,
};

/** A Ness está usando outro programa, e mexer no mouse a interrompe. */
export function isControlling({ name }: RunningAction): boolean {
  return actionIcon(name) === "control";
}

/** Os parâmetros que dizem em que a ação mexeu e, depois, como ficou. */
const ACTION_SUBJECTS = new Map([
  ["download_file", ["url"]],
  ["open_website", ["url"]],
  ["search_web", ["query"]],
  ["read_website", ["url"]],
  ["find_files", ["words"]],
  ["list_folder", ["folder"]],
  ["read_file", ["path"]],
  ["create_folder", ["folder"]],
  ["move_files", ["paths", "folder"]],
  ["rename_file", ["path", "new_name"]],
  ["move_to_recycle_bin", ["paths"]],
  ["open_app", ["name"]],
  ["open_file", ["path"]],
  ["change_window", ["program", "title"]],
  ["change_volume", ["level", "change"]],
  ["control_music", ["program"]],
  ["see_window", ["program", "title", "words"]],
  ["click_item", ["name"]],
  ["type_text", ["name", "text"]],
  ["press_key", ["key"]],
]);
const SUBJECT_LENGTH = 200;

/** Uma ação sem ícone próprio usa o da Ness. */
export function actionIcon(name: string): ActionIconName | undefined {
  return ACTION_ICONS.get(name);
}

function actionContext({ command, every }: Record<string, unknown>) {
  if (typeof command !== "string") return undefined;
  return `${command}${every === true ? "_every" : ""}`;
}

/**
 * Nome da ação para o usuário; uma ação sem tradução mostra o nome interno. Uma
 * que faz várias coisas diz qual: "Fechar janela", e não só "Mudar janela".
 */
export function actionLabel(
  name: string,
  parameters: Record<string, unknown>,
  t: TFunction,
): string {
  return t(`actions.${name}`, {
    context: actionContext(parameters),
    defaultValue: name,
  });
}

/** O mesmo nome enquanto a ação acontece: "Lendo a janela". */
export function doingLabel(
  name: string,
  parameters: Record<string, unknown>,
  t: TFunction,
): string {
  return t(`doing.${name}`, {
    context: actionContext(parameters),
    defaultValue: actionLabel(name, parameters, t),
  });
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

/** Uma lista mostra o primeiro item e quantos são os outros. */
function describeSubject(value: unknown, t: TFunction): string {
  if (typeof value === "number") return String(value);
  const [first, ...others]: unknown[] = Array.isArray(value) ? value : [value];
  if (typeof first !== "string" || !first.trim()) return "";
  const characters = Array.from(first.trim());
  const text = characters.slice(0, SUBJECT_LENGTH).join("");
  const end = characters.length > SUBJECT_LENGTH ? "…" : "";
  const subject = `${revealInvisible(text)}${end}`;
  return others.length
    ? t("parameters.andMore", { first: subject, total: others.length })
    : subject;
}

/** Os parâmetros de uma ação da conversa; vazio se vieram ilegíveis. */
export function actionParameters(input: unknown): Record<string, unknown> {
  return z.record(z.string(), z.unknown()).safeParse(input).data ?? {};
}

/**
 * Em que a ação mexeu, ou "" se não há o que dizer. Sem pedido de permissão, a
 * linha dela na conversa é o único registro do que foi feito.
 */
export function actionSubject(
  name: string,
  parameters: Record<string, unknown>,
  t: TFunction,
): string {
  return (ACTION_SUBJECTS.get(name) ?? [])
    .map((parameter) => {
      const subject = describeSubject(parameters[parameter], t);
      // Quanto o volume mudou, e não como ele ficou.
      return parameter === "change" && Number(subject) > 0
        ? `+${subject}`
        : subject;
    })
    .filter(Boolean)
    .join(" → ");
}

/** O nome da ação e em que ela mexeu, em um texto só. */
export function describePastAction(
  name: string,
  input: unknown,
  t: TFunction,
): string {
  const parameters = actionParameters(input);
  const label = actionLabel(name, parameters, t);
  const subject = actionSubject(name, parameters, t);
  return subject ? `${label} (${subject})` : label;
}

/** Os dados reais e completos: é com eles que a ação é executada. */
export function describeParameters(
  parameters: Record<string, unknown>,
  t: TFunction,
): string {
  // O número de um item da tela só serve ao modelo; o nome dele vem junto.
  const entries = Object.entries(parameters).filter(([key]) => key !== "item");
  const label = (key: string) =>
    revealInvisible(t(`parameters.${key}`, { defaultValue: key }));
  const show = (value: unknown, key?: string) => {
    if (typeof value === "boolean") return t(`parameters.${value}`);
    if (
      (key === "command" || key === "direction") &&
      typeof value === "string"
    ) {
      return revealInvisible(t(`commands.${value}`, { defaultValue: value }));
    }
    return revealInvisible(
      typeof value === "string" ? value : JSON.stringify(value),
    );
  };

  const single = entries
    .filter(([, value]) => !Array.isArray(value))
    .map(([key, value]) =>
      entries.length === 1
        ? show(value, key)
        : `${label(key)}: ${show(value, key)}`,
    );
  // No fim: uma lista comprida esconderia o resto, como o aviso de substituir.
  const lists = entries.flatMap(([key, value]) =>
    Array.isArray(value)
      ? [
          `${label(key)} (${value.length}):`,
          ...value.map((item) => `• ${show(item)}`),
        ]
      : [],
  );
  return [...single, ...lists].join("\n");
}

export function describeConfirmation(
  {
    name,
    parameters,
    mayLeak,
    isLocal,
    manyFiles,
    highRisk,
    program: controlled,
    wholeConversation,
  }: Confirmation,
  t: TFunction,
): { title: string; text: string } {
  // Fora do `t`, que não mostra os caracteres invisíveis.
  const program = controlled ? revealInvisible(controlled) : "";
  const text = [
    // Antes do endereço, que pode ser comprido e esconder o aviso.
    mayLeak && `${t("confirmation.mayLeak")}\n`,
    isLocal && `${t("confirmation.isLocal")}\n`,
    manyFiles && `${t("confirmation.manyFiles", { total: manyFiles })}\n`,
    highRisk && name === "open_file" && `${t("confirmation.mayRunProgram")}\n`,
    highRisk && program && `${t("confirmation.isFinal", { program })}\n`,
    wholeConversation && program && `${t("confirmation.wholeConversation", { program })}\n`,
    describeParameters(parameters, t),
  ]
    .filter(Boolean)
    .join("\n");
  return {
    title:
      wholeConversation && program
        ? t("confirmation.useProgram", { program })
        : t("confirmation.title", { action: actionLabel(name, parameters, t) }),
    text,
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
  const label = doingLabel(name, parameters, t);
  if (isControlling({ name, parameters, progress })) {
    const title = t("actions.control_screen");
    const step = describePastAction(name, parameters, t);
    const lines = [step === title ? "" : step, t("chat.moveMouse")];
    return { title, summary: title, text: lines.filter(Boolean).join("\n") };
  }
  const percent = progress === null ? null : `${Math.floor(progress * 100)}%`;
  return {
    title: percent ? `${label} · ${percent}` : `${label}…`,
    // Na ilha recolhida o fim do texto é cortado, e o número importa mais.
    summary: percent ? `${percent} · ${label}` : `${label}…`,
    text: describeParameters(parameters, t),
  };
}
