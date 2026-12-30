import { useEffect, useState } from "react";

import { watchMedia, type Media } from "@/core/media";

/** Pausada há mais tempo que isto, a mídia dá lugar à conversa. */
const PAUSED_TIME = 60_000;

/**
 * O que está tocando no computador. `isRecent` diz se toca ou parou há pouco;
 * algo já pausado quando a Ness abriu não é recente.
 */
export function useMedia(enabled: boolean): {
  media: Media | null;
  isRecent: boolean;
} {
  const [media, setMedia] = useState<Media | null>(null);
  const [isRecent, setIsRecent] = useState(false);
  const isPlaying = media?.state === "playing";
  if (isPlaying && !isRecent) setIsRecent(true);

  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    void watchMedia(setMedia, controller.signal);
    return () => {
      controller.abort();
      setMedia(null);
    };
  }, [enabled]);

  useEffect(() => {
    if (isPlaying || !isRecent) return;
    const timer = setTimeout(() => setIsRecent(false), PAUSED_TIME);
    return () => clearTimeout(timer);
  }, [isPlaying, isRecent]);

  return { media, isRecent };
}
