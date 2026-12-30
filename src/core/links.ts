import { apiFetch } from "./api";

export type TextPart = string | { label: string; url: string };

/** `[nome](endereço)` ou só o endereço; um par de parênteses pode ser dele. */
const LINK =
  /\[([^\]\n]+)\]\((https?:\/\/(?:[^\s()]|\([^\s()]*\))+)\)|https?:\/\/(?:[^\s()<>"]|\([^\s()]*\))+/g;

/** Separa os links do resto do texto. */
export function splitLinks(text: string): TextPart[] {
  const parts: TextPart[] = [];
  let end = 0;
  for (const match of text.matchAll(LINK)) {
    // O ponto no fim é da frase, e não do endereço.
    const whole = match[1] ? match[0] : match[0].replace(/[.,;:!?'*\]]+$/, "");
    const url = match[2] ?? whole;
    if (!URL.canParse(url)) continue;
    if (match.index > end) parts.push(text.slice(end, match.index));
    parts.push({ label: match[1] ?? url, url });
    end = match.index + whole.length;
  }
  if (end < text.length) parts.push(text.slice(end));
  return parts;
}

/** Para onde não há como clicar, como a ilha: só os nomes dos links. */
export function withoutLinks(text: string): string {
  return splitLinks(text)
    .map((part) => (typeof part === "string" ? part : part.label))
    .join("");
}

/**
 * O site de um link, se o nome dele não disser. O modelo escreve o nome, e um
 * texto que ele leu poderia fazê-lo disfarçar o endereço.
 */
export function hiddenHost({ label, url }: { label: string; url: string }) {
  const host = new URL(url).host.replace(/^www\./, "");
  const name = label
    .trim()
    .toLowerCase()
    .replace(/^www\./, "");
  return label === url || name === host ? null : host;
}

/** No navegador da pessoa: aqui, o link tomaria o lugar do app. */
export async function openLink(url: string): Promise<void> {
  const response = await apiFetch("links/open", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url }),
  });
  if (!response.ok) {
    throw new Error(`Could not open the link (${response.status})`);
  }
}
