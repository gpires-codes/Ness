import { apiFetch } from "./api";

/** Só estes abrem: um `file:` executaria um programa. */
export function isWebAddress(url: unknown): url is string {
  return (
    typeof url === "string" && /^https?:\/\//i.test(url) && URL.canParse(url)
  );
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
