import type { TFunction } from "i18next";
import { z } from "zod";

/**
 * Pedido de permissão para uma ação da Ness.
 * Este arquivo entra nas duas páginas: não importar o chat aqui.
 */
export const confirmationSchema = z.object({
  id: z.string().min(1),
  name: z.string().min(1),
  parameters: z.record(z.string(), z.unknown()),
});
export type Confirmation = z.infer<typeof confirmationSchema>;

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

/** O pedido em texto, com os dados reais e completos: é o que será executado. */
export function describeConfirmation(
  { name, parameters }: Confirmation,
  t: TFunction,
): { title: string; text: string } {
  const entries = Object.entries(parameters).map(([key, value]) => [
    key,
    typeof value === "string" ? value : JSON.stringify(value),
  ]);
  const lines =
    entries.length === 1
      ? [entries[0][1]]
      : entries.map(([key, value]) => `${key}: ${value}`);

  return {
    title: t("confirmation.title", { action: actionLabel(name, t) }),
    text: lines.map(revealInvisible).join("\n"),
  };
}
