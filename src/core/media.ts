import { z } from "zod";

import { apiFetch } from "./api";
import { watchEvents } from "./events";

/** O que está tocando, ou pausado, em um programa do computador. */
const mediaSchema = z
  .object({
    id: z.string().min(1),
    program: z.string(),
    state: z.enum(["playing", "paused"]),
    title: z.string(),
    artist: z.string(),
    cover: z.string().startsWith("data:image/jpeg;base64,").nullable(),
    can_skip: z.boolean(),
    can_go_back: z.boolean(),
  })
  .transform(({ can_skip, can_go_back, ...media }) => ({
    ...media,
    canSkip: can_skip,
    canGoBack: can_go_back,
  }));
export type Media = z.infer<typeof mediaSchema>;

const mediaEventSchema = z.object({ media: mediaSchema.nullable() });

export const mediaCommands = ["previous", "play", "pause", "next"] as const;
export type MediaCommand = (typeof mediaCommands)[number];

/** O que toca ao conectar e a cada mudança; null se não há nada. */
export function watchMedia(
  onChange: (media: Media | null) => void,
  signal: AbortSignal,
): Promise<void> {
  const receive = (data: unknown) => {
    const result = mediaEventSchema.safeParse(data);
    if (result.success) onChange(result.data.media);
    else console.error("Invalid media event", result.error);
  };
  return watchEvents("media/events", receive, signal);
}

/** O cartão muda quando a API avisar, e não aqui. */
export async function controlMedia(
  id: string,
  command: MediaCommand,
): Promise<void> {
  const response = await apiFetch(`media/${command}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id }),
  });
  if (!response.ok) {
    throw new Error(`Could not control the media (${response.status})`);
  }
}
