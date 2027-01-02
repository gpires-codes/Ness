import type { TFunction } from "i18next";
import { z } from "zod";

import { apiFetch } from "./api";
import { watchEvents } from "./events";
import { NESS_SOURCE, type Notice } from "./notices";

const downloadSchema = z
  .object({
    id: z.string().min(1),
    name: z.string(),
    /** Os terminados ficam na lista até a pessoa os dispensar. */
    state: z.enum(["running", "done", "failed"]),
    /** De 0 a 1, ou null se o site não disse o tamanho. */
    progress: z.number().min(0).max(1).nullable(),
    is_private: z.boolean(),
  })
  .transform(({ is_private, ...download }) => ({
    ...download,
    /** De uma conversa anônima. */
    isPrivate: is_private,
  }));
export type Download = z.infer<typeof downloadSchema>;

const downloadsEventSchema = z.object({ downloads: z.array(downloadSchema) });

/** Entrega a lista inteira ao conectar e a cada mudança. */
export function watchDownloads(
  onChange: (downloads: Download[]) => void,
  signal: AbortSignal,
): Promise<void> {
  const receive = (data: unknown) => {
    const result = downloadsEventSchema.safeParse(data);
    if (result.success) onChange(result.data.downloads);
    else console.error("Invalid downloads event", result.error);
  };
  return watchEvents("downloads/events", receive, signal);
}

/** Cancela um em andamento ou dispensa um terminado. */
export async function removeDownload(id: string): Promise<void> {
  const response = await apiFetch(`downloads/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
  // 404: já saiu da lista; não há mais o que fazer.
  if (!response.ok && response.status !== 404) {
    throw new Error(`Could not remove the download (${response.status})`);
  }
}

export function formatPercent(progress: number): string {
  return `${Math.floor(progress * 100)}%`;
}

/** "Baixando · 45%", "Download concluído" ou "O download falhou". */
export function downloadStatus(
  { state, progress }: Pick<Download, "state" | "progress">,
  t: TFunction,
): string {
  if (state === "done") return t("notice.downloadDone");
  if (state === "failed") return t("notice.downloadFailed");
  return progress === null
    ? t("download.running")
    : `${t("download.running")} · ${formatPercent(progress)}`;
}

/** Só os terminados avisam, com o som e a notificação das respostas. */
export function downloadNotices(downloads: Download[], t: TFunction): Notice[] {
  return downloads
    .filter(({ state }) => state !== "running")
    .map((download) => ({
      id: `download:${download.id}`,
      source: NESS_SOURCE,
      kind: "reply",
      title: downloadStatus(download, t),
      // O Windows guarda as notificações, e a conversa anônima não fica em
      // lugar nenhum.
      text: download.isPrivate ? t("chat.anonymous") : download.name,
    }));
}
