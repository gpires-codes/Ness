import { invoke } from "@tauri-apps/api/core";
import { emitTo, listen } from "@tauri-apps/api/event";
import { z } from "zod";

import { actionIconNames } from "./actions";
import { mediaCommands } from "./media";

/**
 * Troca de mensagens entre a janela principal, dona do chat, e a ilha.
 * Este arquivo entra nas duas páginas: não importar o chat aqui.
 */
const MAIN_WINDOW = "main";
const ISLAND_WINDOW = "island";
const CARDS_EVENT = "island:cards";
const SETTINGS_EVENT = "island:settings";
const REQUEST_EVENT = "island:request";
/** Vem do Rust: ela some com um programa em tela cheia. */
const VISIBLE_EVENT = "island:visible";

/** O campo de mensagem é da conversa, e não de um cartão qualquer. */
export const CHAT_CARD = "chat";
export const OPEN_APP_ACTION = "open-app";

/**
 * Uma atividade mostrada na ilha. Só dados, sem componentes nem funções: a
 * ilha não sabe de onde o cartão veio e não executa nada.
 */
const cardSchema = z.object({
  /** O mesmo enquanto a atividade durar. */
  id: z.string().min(1),
  icon: z.enum([
    "ness",
    "error",
    "question",
    "timer",
    "alarm",
    ...actionIconNames,
  ]),
  title: z.string(),
  /** Texto curto para a ilha recolhida; sem ele, aparece o título. */
  summary: z.string().optional(),
  text: z.string(),
  /** A última pergunta e a resposta, no lugar do texto. */
  chat: z
    .object({
      question: z.string(),
      reply: z.array(
        z.object({
          /** "text" é Markdown; "note", uma linha sobre o que foi feito. */
          type: z.enum(["text", "note"]),
          text: z.string(),
        }),
      ),
    })
    .optional(),
  /** O que está tocando, no lugar do texto. */
  media: z
    .object({
      title: z.string(),
      artist: z.string(),
      cover: z.string().startsWith("data:image/jpeg;base64,").nullable(),
      isPlaying: z.boolean(),
    })
    .optional(),
  /** Espera uma resposta da pessoa: aparece na hora com a ilha aberta. */
  urgent: z.boolean().optional(),
  /** Quando vence, em milissegundos; a ilha calcula e mostra o que falta. */
  until: z.number().optional(),
  /** De 0 a 1, ou "indeterminate" quando não dá para medir. */
  progress: z
    .union([z.number().min(0).max(1), z.literal("indeterminate")])
    .optional(),
  actions: z.array(
    z.object({
      id: z.string().min(1),
      label: z.string(),
      /** Destaca o botão. */
      primary: z.boolean().optional(),
      /** O botão mostra só o ícone. */
      icon: z.enum(mediaCommands).optional(),
      disabled: z.boolean().optional(),
    }),
  ),
  /** Mostra o campo de mensagem; "busy" deixa escrever, mas não enviar. */
  message: z.enum(["ready", "busy"]).optional(),
});
export type Card = z.infer<typeof cardSchema>;

/** Do mais para o menos importante. Sempre há um, nem que seja a conversa. */
const cardsSchema = z
  .array(cardSchema)
  .min(1)
  .refine((cards) => new Set(cards.map(({ id }) => id)).size === cards.length, {
    error: "Repeated card id",
  });

/** Só leitura: quem grava as configurações é a janela principal. */
const islandSettingsSchema = z.object({
  enabled: z.boolean(),
  theme: z.enum(["system", "light", "dark", "glass"]),
  language: z.string(),
});
export type IslandSettings = z.infer<typeof islandSettingsSchema>;

const islandRequestSchema = z.discriminatedUnion("type", [
  /** Pedem o valor atual, porque a ilha pode carregar depois do app. */
  z.object({ type: z.literal("cards") }),
  z.object({ type: z.literal("settings") }),
  z.object({ type: z.literal("send"), text: z.string().trim().min(1) }),
  /** Clique em um botão de um cartão. */
  z.object({
    type: z.literal("action"),
    card: z.string().min(1),
    action: z.string().min(1),
  }),
]);
export type IslandRequest = z.infer<typeof islandRequestSchema>;

/** Escuta um evento, descartando o que não segue o schema. */
function subscribe<T>(
  window: string,
  event: string,
  schema: z.ZodType<T>,
  handler: (payload: T) => void,
  onReady?: () => void,
): () => void {
  let active = true;
  const listening = listen<unknown>(
    event,
    ({ payload }) => {
      if (!active) return;
      const result = schema.safeParse(payload);
      if (result.success) handler(result.data);
      else console.error(`Invalid ${event} event`, result.error);
    },
    { target: window },
  );
  listening
    .then(() => {
      if (active) onReady?.();
    })
    .catch(console.error);

  return () => {
    active = false;
    listening.then((unlisten) => unlisten()).catch(() => {});
  };
}

/**
 * Cria a função que envia um valor à ilha, um envio por vez. O Tauri não
 * garante a ordem de envios simultâneos, e um "pensando" atrasado poderia
 * chegar depois da resposta. O que muda durante um envio vira só o mais novo.
 */
function createPublisher<T extends object>(
  event: string,
): (value: T) => Promise<void> {
  let pending: T | undefined;
  let sending = false;

  return async (value) => {
    pending = value;
    if (sending) return;
    sending = true;
    while (pending) {
      const next = pending;
      pending = undefined;
      try {
        await emitTo(ISLAND_WINDOW, event, next);
      } catch (error) {
        console.error(error);
      }
    }
    sending = false;
  };
}

export const createCardsPublisher = () => createPublisher<Card[]>(CARDS_EVENT);
export const createSettingsPublisher = () =>
  createPublisher<IslandSettings>(SETTINGS_EVENT);

export function onIslandRequest(
  handler: (request: IslandRequest) => void,
): () => void {
  return subscribe(MAIN_WINDOW, REQUEST_EVENT, islandRequestSchema, handler);
}

/** Recebe os cartões, começando pelos atuais. */
export function onIslandCards(handler: (cards: Card[]) => void): () => void {
  return subscribe(ISLAND_WINDOW, CARDS_EVENT, cardsSchema, handler, () =>
    requestFromIsland({ type: "cards" }),
  );
}

/** Recebe as configurações da ilha, começando pelas atuais. */
export function onIslandSettings(
  handler: (settings: IslandSettings) => void,
): () => void {
  return subscribe(
    ISLAND_WINDOW,
    SETTINGS_EVENT,
    islandSettingsSchema,
    handler,
    () => requestFromIsland({ type: "settings" }),
  );
}

/** Avisa quando a ilha some ou volta, para não animar à toa. */
export function onIslandVisible(
  handler: (visible: boolean) => void,
): () => void {
  return subscribe(ISLAND_WINDOW, VISIBLE_EVENT, z.boolean(), handler);
}

/** Expandida e à vista. Pergunta ao Rust, porque um evento pode atrasar. */
export async function isIslandOpen(): Promise<boolean> {
  try {
    return await invoke<boolean>("is_island_open");
  } catch (error) {
    // Só existe no Windows.
    console.error(error);
    return false;
  }
}

export function requestFromIsland(request: IslandRequest): void {
  emitTo(MAIN_WINDOW, REQUEST_EVENT, request).catch(console.error);
}
