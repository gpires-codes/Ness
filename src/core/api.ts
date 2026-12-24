import { invoke } from "@tauri-apps/api/core";

import { isTauri } from "./platform";

/**
 * Endereço de mentira: a porta da API muda a cada vez que o app abre, e
 * `apiFetchUrl` troca este endereço pelo verdadeiro.
 */
export const API_BASE_URL = "http://ness.invalid/";
const API_ORIGIN = new URL(API_BASE_URL).origin;

interface ApiConnection {
  url: string;
  token: string;
}

let connection: Promise<ApiConnection> | undefined;

/** Espera a API abrir; se ela falhar, a próxima chamada pergunta de novo. */
function getConnection(): Promise<ApiConnection> {
  connection ??= Promise.all([
    invoke<string>("get_api_url"),
    invoke<string>("get_api_token"),
  ]).then(
    ([url, token]) => ({ url, token }),
    (error: unknown) => {
      connection = undefined;
      // O Rust devolve o erro como texto.
      throw error instanceof Error ? error : new Error(String(error));
    },
  );
  return connection;
}

export async function apiFetchUrl(
  input: RequestInfo | URL,
  init: RequestInit = {},
): Promise<Response> {
  if (!isTauri) {
    throw new Error("The Ness API is only available from the Tauri app");
  }

  const requestUrl = input instanceof Request ? input.url : input.toString();
  const url = new URL(requestUrl, API_BASE_URL);
  if (url.origin !== API_ORIGIN) {
    throw new Error("Ness API requests must target the local API");
  }

  const { url: apiUrl, token } = await getConnection();
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);

  return fetch(new URL(url.pathname + url.search, apiUrl), {
    ...init,
    headers,
  });
}

export function apiFetch(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  return apiFetchUrl(new URL(path, API_BASE_URL), init);
}
