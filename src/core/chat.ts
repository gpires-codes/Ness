import { fetchServerSentEvents } from "@tanstack/ai-client";
import { z } from "zod";

import { apiFetch, apiFetchUrl } from "./api";
import type { Confirmation } from "./confirmation";
import type { IslandState } from "./island";

export const modelCapabilities = ["chat", "stt", "tts"] as const;
export type ModelCapability = (typeof modelCapabilities)[number];

const chatModelSchema = z.object({
  id: z.string().min(1),
  label: z.string().min(1),
  provider: z.string().min(1),
  capabilities: z.array(z.enum(modelCapabilities)),
});

export type ChatModel = z.infer<typeof chatModelSchema>;
export type ChatTurn = {
  id: string;
  role: "user" | "assistant";
  content: string;
};

export function shouldShowThinkingLoader(
  messages: ChatTurn[],
  isLoading: boolean,
): boolean {
  if (!isLoading) return false;

  let lastUserIndex = -1;
  for (let index = 0; index < messages.length; index += 1) {
    if (messages[index].role === "user") lastUserIndex = index;
  }
  if (lastUserIndex === -1) return messages.length === 0;

  return !messages
    .slice(lastUserIndex + 1)
    .some((message) => message.role === "assistant" && message.content.length > 0);
}

/** Resume a conversa para a ilha. */
export function toIslandState(
  messages: ChatTurn[],
  isLoading: boolean,
  error: string | undefined,
  confirmation: Confirmation | null,
): IslandState {
  if (confirmation) return { status: "confirming", confirmation };
  if (shouldShowThinkingLoader(messages, isLoading)) {
    return { status: "thinking" };
  }
  if (!isLoading && error) return { status: "error", message: error };

  const lastReply = messages
    .filter((message) => message.role === "assistant")
    .at(-1);
  return {
    status: isLoading ? "responding" : "idle",
    reply: lastReply?.content ?? "",
  };
}

/** Nome do evento com que a API pede uma confirmação durante a resposta. */
export const CONFIRMATION_EVENT = "ness.confirmation";

const actionResultSchema = z.object({
  outcome: z.enum(["done", "denied", "failed", "unavailable"]),
});
export type ActionOutcome = z.infer<typeof actionResultSchema>["outcome"];

/** O que aconteceu com uma ação, ou null se ela ainda não terminou. */
export function actionOutcome(output: unknown): ActionOutcome | null {
  const result = actionResultSchema.safeParse(output);
  return result.success ? result.data.outcome : null;
}

const chatModelsSchema = z.array(chatModelSchema);
const errorSchema = z.object({ detail: z.string() });

export function resolveSelectedModel(
  models: ChatModel[],
  preferredModel: unknown,
): string {
  if (
    typeof preferredModel === "string" &&
    models.some((model) => model.id === preferredModel)
  ) {
    return preferredModel;
  }
  return models[0]?.id ?? "";
}

/** Erro HTTP cuja mensagem veio da API e pode ser mostrada ao usuário. */
class ChatApiError extends Error {}

async function readErrorDetail(response: Response): Promise<string | null> {
  try {
    const error = errorSchema.safeParse(await response.json());
    return error.success ? error.data.detail : null;
  } catch {
    return null; // resposta sem JSON
  }
}

/** O adapter do TanStack descarta o corpo dos erros; aqui o `detail` é lido antes. */
async function chatFetch(
  input: RequestInfo | URL,
  init?: RequestInit,
): Promise<Response> {
  const response = await apiFetchUrl(input, init);
  if (!response.ok) {
    const detail = await readErrorDetail(response.clone());
    if (detail) throw new ChatApiError(detail);
  }
  return response;
}

function chatErrorMessage(error: unknown, fallback: string): string {
  if (!(error instanceof Error)) return fallback;
  // O adapter embrulha as falhas do fetch; a original fica em `cause`.
  if (error.cause instanceof ChatApiError) return error.cause.message;
  return error.cause === undefined ? error.message : fallback;
}

/**
 * Conexão SSE cujos erros já saem legíveis. A tradução precisa ser feita aqui:
 * o ChatClient repassa só o texto do erro, sem o `cause`.
 */
export function createChatConnection(
  url: string,
  fallbackMessage: () => string,
): ReturnType<typeof fetchServerSentEvents> {
  const connection = fetchServerSentEvents(url, { fetchClient: chatFetch });
  return {
    ...connection,
    async *connect(messages, data, abortSignal, runContext) {
      try {
        yield* connection.connect(messages, data, abortSignal, runContext);
      } catch (error) {
        if (abortSignal?.aborted) throw error;
        throw new Error(chatErrorMessage(error, fallbackMessage()), {
          cause: error,
        });
      }
    },
  };
}

/** Responde a um pedido de confirmação. */
export async function answerConfirmation(
  id: string,
  approved: boolean,
): Promise<void> {
  const response = await apiFetch(
    `chat/confirmations/${encodeURIComponent(id)}`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approved }),
    },
  );
  // 404: já foi respondido ou a conversa acabou; não há mais o que fazer.
  if (!response.ok && response.status !== 404) {
    throw new Error(
      (await readErrorDetail(response)) ??
        `Could not answer the confirmation (${response.status})`,
    );
  }
}

export async function getModels(
  capability: ModelCapability,
): Promise<ChatModel[]> {
  const response = await apiFetch(
    `chat/models?capability=${encodeURIComponent(capability)}`,
  );
  if (!response.ok) {
    throw new Error(
      (await readErrorDetail(response)) ??
        `Could not load ${capability} models (${response.status})`,
    );
  }

  const result = chatModelsSchema.safeParse(await response.json());
  if (
    !result.success ||
    result.data.some((model) => !model.capabilities.includes(capability))
  ) {
    throw new Error("The API returned an invalid model catalog");
  }
  return result.data;
}
