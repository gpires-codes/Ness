import { emitTo, listen } from "@tauri-apps/api/event";
import { z } from "zod";

import { confirmationSchema } from "./confirmation";

/**
 * Troca de mensagens entre a janela principal, dona do chat, e a ilha.
 * Este arquivo entra nas duas páginas: não importar o chat aqui.
 */
const MAIN_WINDOW = "main";
const ISLAND_WINDOW = "island";
const STATE_EVENT = "island:state";
const SETTINGS_EVENT = "island:settings";
const REQUEST_EVENT = "island:request";

const islandStateSchema = z.discriminatedUnion("status", [
  /** `reply` é a última resposta; vazio se ainda não houve nenhuma. */
  z.object({ status: z.literal("idle"), reply: z.string() }),
  z.object({ status: z.literal("thinking") }),
  z.object({ status: z.literal("responding"), reply: z.string() }),
  z.object({ status: z.literal("error"), message: z.string() }),
  z.object({
    status: z.literal("confirming"),
    confirmation: confirmationSchema,
  }),
]);
export type IslandState = z.infer<typeof islandStateSchema>;

/** Só leitura: quem grava as configurações é a janela principal. */
const islandSettingsSchema = z.object({
  enabled: z.boolean(),
  theme: z.enum(["system", "light", "dark", "glass"]),
  language: z.string(),
});
export type IslandSettings = z.infer<typeof islandSettingsSchema>;

const islandRequestSchema = z.discriminatedUnion("type", [
  /** Pedem o valor atual, porque a ilha pode carregar depois do app. */
  z.object({ type: z.literal("state") }),
  z.object({ type: z.literal("settings") }),
  z.object({ type: z.literal("send"), text: z.string().trim().min(1) }),
  z.object({ type: z.literal("open") }),
  z.object({
    type: z.literal("confirm"),
    id: z.string().min(1),
    approved: z.boolean(),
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
 * garante a ordem de envios simultâneos, e um "respondendo" atrasado poderia
 * chegar depois do "parada". O que muda durante um envio vira só o mais novo.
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

export const createStatePublisher = () =>
  createPublisher<IslandState>(STATE_EVENT);
export const createSettingsPublisher = () =>
  createPublisher<IslandSettings>(SETTINGS_EVENT);

export function onIslandRequest(
  handler: (request: IslandRequest) => void,
): () => void {
  return subscribe(MAIN_WINDOW, REQUEST_EVENT, islandRequestSchema, handler);
}

/** Recebe o estado do chat, começando pelo atual. */
export function onIslandState(
  handler: (state: IslandState) => void,
): () => void {
  return subscribe(ISLAND_WINDOW, STATE_EVENT, islandStateSchema, handler, () =>
    requestFromIsland({ type: "state" }),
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

export function requestFromIsland(request: IslandRequest): void {
  emitTo(MAIN_WINDOW, REQUEST_EVENT, request).catch(console.error);
}
