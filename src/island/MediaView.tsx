import { Music } from "lucide-react";

import type { Card } from "@/core/island";
import { cn } from "@/lib/utils";

type Media = NonNullable<Card["media"]>;

export function MediaCover({
  media,
  className,
}: {
  media: Media;
  className: string;
}) {
  return media.cover ? (
    <img
      src={media.cover}
      alt=""
      draggable={false}
      className={cn("shrink-0 object-cover", className)}
    />
  ) : (
    <span
      className={cn(
        "flex shrink-0 items-center justify-center bg-foreground/10",
        className,
      )}
    >
      <Music className="size-1/2" />
    </span>
  );
}

/** Barrinhas que se mexem enquanto toca. */
export function MediaBars({ isPlaying }: { isPlaying: boolean }) {
  return (
    <span aria-hidden data-playing={isPlaying} className="media-bars">
      <span />
      <span />
      <span />
      <span />
    </span>
  );
}

export function MediaDetails({ media }: { media: Media }) {
  return (
    <div className="flex items-center gap-3">
      <MediaCover media={media} className="size-14 rounded-md" />
      <div className="min-w-0">
        <p className="truncate font-medium" title={media.title}>
          {media.title}
        </p>
        {media.artist && (
          <p className="truncate text-xs text-muted-foreground">
            {media.artist}
          </p>
        )}
      </div>
    </div>
  );
}
