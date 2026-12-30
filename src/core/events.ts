import { apiFetch } from "./api";

const FIRST_WAIT = 1_000;
const MAX_WAIT = 30_000;

function sleep(time: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    const finish = () => {
      clearTimeout(timer);
      signal.removeEventListener("abort", finish);
      resolve();
    };
    const timer = setTimeout(finish, time);
    signal.addEventListener("abort", finish);
  });
}

/** Dados de cada evento, que pode chegar dividido ou junto de outros. */
async function* readEvents(
  body: ReadableStream<Uint8Array>,
): AsyncGenerator<unknown> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) return;
      buffer += decoder.decode(value, { stream: true });
      const events = buffer.split("\n\n");
      buffer = events.pop() ?? "";
      for (const event of events) {
        if (event.startsWith("data: ")) yield JSON.parse(event.slice(6));
      }
    }
  } finally {
    reader.cancel().catch(() => {});
  }
}

/**
 * Entrega cada evento da API, reconectando até o `signal` ser abortado.
 * `EventSource` não serve: ele não envia o token.
 */
export async function watchEvents(
  path: string,
  onEvent: (data: unknown) => void,
  signal: AbortSignal,
): Promise<void> {
  let wait = FIRST_WAIT;
  while (!signal.aborted) {
    try {
      const response = await apiFetch(path, { signal });
      if (!response.ok || !response.body) {
        throw new Error(`Could not follow ${path} (${response.status})`);
      }
      for await (const data of readEvents(response.body)) {
        if (signal.aborted) return;
        wait = FIRST_WAIT;
        onEvent(data);
      }
    } catch (error) {
      if (signal.aborted) return;
      console.error(error);
    }
    await sleep(wait, signal);
    wait = Math.min(wait * 2, MAX_WAIT);
  }
}
