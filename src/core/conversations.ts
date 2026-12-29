import type { UIMessage } from "@tanstack/ai-client";
import { z } from "zod";

import { apiFetch } from "./api";
import { readErrorDetail } from "./chat";

/** Uma conversa na lista, sem as mensagens. */
const summarySchema = z.object({
  id: z.uuid(),
  /** Vazio quando a primeira mensagem não tem texto. */
  title: z.string(),
});
export type ConversationSummary = z.infer<typeof summarySchema>;

/**
 * Só o que a tela usa é conferido; o resto passa como veio, para uma
 * gravação seguinte não perder nada.
 */
const messageSchema = z.looseObject({
  id: z.string().min(1),
  role: z.enum(["system", "user", "assistant", "activity"]),
  parts: z.array(z.looseObject({ type: z.string() })),
  createdAt: z.coerce.date().optional(),
});
const conversationSchema = z.object({ messages: z.array(messageSchema) });

/** Gravar a cada pedaço da resposta seria demais. */
const SAVE_INTERVAL = 1_000;
const RETRY_INTERVAL = 5_000;

/** Resposta de erro da API. */
export class ConversationsError extends Error {
  constructor(
    status: number,
    /** Explicação da API que pode ser mostrada, se houver. */
    readonly reason: string | null,
  ) {
    super(reason ?? `The conversations request failed (${status})`);
    /** Tentar de novo não resolve: o problema é o pedido, e não o momento. */
    this.refused = status >= 400 && status < 500;
  }
  readonly refused: boolean;
}

async function request(path: string, init?: RequestInit): Promise<Response> {
  const response = await apiFetch(path, init);
  if (response.ok) return response;
  throw new ConversationsError(
    response.status,
    await readErrorDetail(response),
  );
}

/** Da mais recente para a mais antiga. */
export async function listConversations(): Promise<ConversationSummary[]> {
  const response = await request("conversations");
  return z.array(summarySchema).parse(await response.json());
}

export async function readConversation(id: string): Promise<UIMessage[]> {
  const response = await request(`conversations/${encodeURIComponent(id)}`);
  const { messages } = conversationSchema.parse(await response.json());
  return messages as unknown as UIMessage[];
}

/**
 * Marca onde a conversa está enquanto a resposta chega. A gravação seguinte
 * já sai sem a marca; ela só sobra se o app fechar no meio.
 */
function markUnfinished(messages: readonly UIMessage[]): UIMessage[] {
  return messages.map((message, index) =>
    index === messages.length - 1
      ? { ...message, metadata: { ...message.metadata, interrupted: true } }
      : message,
  );
}

export function wasInterrupted(message: Pick<UIMessage, "metadata">): boolean {
  return message.metadata?.interrupted === true;
}

/**
 * Salva a conversa inteira, uma gravação por vez: durante a resposta, no
 * máximo uma por segundo; quando ela termina, na hora. Uma falha passageira é
 * tentada de novo. `onResult` recebe o erro, ou null quando deu certo.
 */
export function createConversationSaver(
  onResult: (error: unknown) => void,
): (id: string, messages: readonly UIMessage[], responding: boolean) => void {
  /** A versão mais nova de cada conversa que ainda não foi enviada. */
  const pending = new Map<string, UIMessage[]>();
  let timer: ReturnType<typeof setTimeout> | undefined;
  let saving = false;

  function schedule(wait: number) {
    timer ??= setTimeout(() => void savePending(), wait);
  }

  async function savePending() {
    clearTimeout(timer);
    timer = undefined;
    if (saving) return;
    saving = true;
    let failed = false;
    for (const id of [...pending.keys()]) {
      // Lida só agora: pode ter mudado enquanto a anterior era salva.
      const messages = pending.get(id)!;
      pending.delete(id);
      try {
        await request(`conversations/${encodeURIComponent(id)}`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ messages }),
        });
        onResult(null);
      } catch (error) {
        onResult(error);
        if (error instanceof ConversationsError && error.refused) continue;
        failed = true;
        // Durante o envio pode ter chegado uma versão mais nova.
        if (!pending.has(id)) pending.set(id, messages);
      }
    }
    saving = false;
    if (pending.size === 0) return;
    if (failed) {
      clearTimeout(timer);
      timer = undefined;
      schedule(RETRY_INTERVAL);
    } else if (!timer) {
      // Pedida durante o envio, e com pressa: a que espera já tem um timer.
      void savePending();
    }
  }

  return (id, messages, responding) => {
    pending.set(id, responding ? markUnfinished(messages) : [...messages]);
    if (responding) schedule(SAVE_INTERVAL);
    else void savePending();
  };
}
