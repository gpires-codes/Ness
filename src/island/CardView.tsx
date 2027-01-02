import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  AlarmClock,
  Pause,
  Play,
  ShieldQuestionMark,
  SkipBack,
  SkipForward,
  Timer,
  TriangleAlert,
} from "lucide-react";

import { ActionIcon } from "@/components/ActionIcon";
import { Button } from "@/components/ui/button";
import type { Card } from "@/core/island";
import { cn } from "@/lib/utils";

import { ChatExchange } from "./ChatExchange";
import { formatCountdown } from "./countdown";
import { MediaBars, MediaCover, MediaDetails } from "./MediaView";

const BUTTON_ICONS = {
  previous: SkipBack,
  play: Play,
  pause: Pause,
  next: SkipForward,
};

function CardIcon({ card }: { card: Card }) {
  if (card.icon === "error") {
    return <TriangleAlert className="size-4 shrink-0 text-destructive" />;
  }
  if (card.icon === "question") {
    return (
      <ShieldQuestionMark className="size-4 shrink-0 text-amber-500 motion-safe:animate-pulse" />
    );
  }
  if (card.icon === "alarm") {
    return (
      <AlarmClock className="size-4 shrink-0 text-amber-500 motion-safe:animate-pulse" />
    );
  }
  if (card.icon === "timer") {
    return <Timer className="size-4 shrink-0 text-emerald-500" />;
  }
  if (card.icon !== "ness") {
    return (
      <ActionIcon name={card.icon} isRunning={card.progress !== undefined} />
    );
  }
  return (
    <span
      className={cn(
        "size-2 shrink-0 rounded-full bg-emerald-500",
        card.progress !== undefined && "motion-safe:animate-pulse",
      )}
    />
  );
}

function CardProgress({ value }: { value: number | "indeterminate" }) {
  const measured = value !== "indeterminate";
  return (
    <span
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={1}
      aria-valuenow={measured ? value : undefined}
      className="absolute inset-x-0 bottom-0 h-0.5 overflow-hidden"
    >
      <span
        className={cn(
          "block h-full bg-emerald-500",
          !measured && "island-progress",
        )}
        style={measured ? { width: `${value * 100}%` } : undefined}
      />
    </span>
  );
}

/** Quanto falta. Troca no segundo exato, pelo relógio: nada se acumula. */
function Countdown({ until }: { until: number }) {
  const [text, setText] = useState(() => formatCountdown(until - Date.now()));

  useEffect(() => {
    let timer: number;
    function update() {
      const left = until - Date.now();
      setText(formatCountdown(left));
      if (left > 0) timer = window.setTimeout(update, left % 1000 || 1000);
    }
    update();
    return () => window.clearTimeout(timer);
  }, [until]);

  return <span role="timer">{text}</span>;
}

/** Linha que aparece sempre; na ilha recolhida, é tudo o que se vê. */
export function CardHeader({
  card,
  expanded,
  onClick,
}: {
  card: Card;
  expanded: boolean;
  onClick: () => void;
}) {
  if (card.media && !expanded) {
    return (
      <button
        type="button"
        aria-expanded={false}
        className="flex h-8 w-full items-center gap-2 pr-2.5 pl-1.5 outline-none"
        onClick={onClick}
      >
        <MediaCover media={card.media} className="size-5 rounded-sm" />
        <span className="min-w-0 flex-1 truncate text-left text-xs">
          {card.summary}
        </span>
        <MediaBars isPlaying={card.media.isPlaying} />
      </button>
    );
  }
  return (
    <button
      type="button"
      aria-expanded={expanded}
      className="relative flex h-8 w-full items-center justify-center gap-2 px-3 outline-none"
      onClick={onClick}
    >
      {card.media ? (
        <MediaBars isPlaying={card.media.isPlaying} />
      ) : (
        <CardIcon card={card} />
      )}
      {/*
        O limite deixa espaço para seis pontinhos. Uma margem no botão também
        valeria no início da animação, cortando e empurrando o título.
      */}
      <span className="max-w-43 truncate tabular-nums">
        {card.until !== undefined && (
          <>
            <Countdown until={card.until} />
            {" · "}
          </>
        )}
        {(!expanded && card.summary) || card.title}
      </span>
      {card.progress !== undefined && <CardProgress value={card.progress} />}
    </button>
  );
}

const DOT_COLORS: Record<Card["icon"], string> = {
  ness: "bg-foreground",
  error: "bg-destructive",
  question: "bg-amber-500",
  timer: "bg-emerald-500",
  alarm: "bg-amber-500",
  download: "bg-emerald-500",
  website: "bg-emerald-500",
  file: "bg-emerald-500",
  app: "bg-emerald-500",
  window: "bg-emerald-500",
  sound: "bg-emerald-500",
  control: "bg-emerald-500",
};

/** Troca de cartão. O que chegou durante a leitura pulsa até ser visto. */
export function CardDots({
  cards,
  shown,
  isNew,
  onShow,
}: {
  cards: Card[];
  shown: Card;
  isNew: (card: Card) => boolean;
  onShow: (id: string) => void;
}) {
  return (
    <div className="absolute top-0 right-2 flex h-8">
      {cards.map((card) => (
        <button
          key={card.id}
          type="button"
          title={card.title}
          aria-label={card.title}
          aria-current={card === shown}
          className="group/dot flex w-4 items-center justify-center outline-none"
          onClick={() => onShow(card.id)}
        >
          <span
            className={cn(
              "size-1.5 rounded-full transition-[opacity,scale] group-hover/dot:opacity-100 group-focus-visible/dot:ring-2 group-focus-visible/dot:ring-ring",
              DOT_COLORS[card.icon],
              card !== shown && "opacity-40",
              isNew(card) &&
                "scale-150 opacity-100 motion-safe:animate-pulse",
            )}
          />
        </button>
      ))}
    </div>
  );
}

/**
 * Alturas da ilha aberta; a maior é a da janela, em `island.rs`. Poucas, para
 * ela não se mexer a cada linha que chega.
 */
const HEIGHTS = [150, 205, 260];
/** A barra, os botões e as margens. */
const AROUND_TEXT = 80;

/** A menor em que o texto cabe; se não couber em nenhuma, ele rola. */
function heightFor(textHeight: number): number {
  return (
    HEIGHTS.find((height) => textHeight <= height - AROUND_TEXT) ??
    HEIGHTS[HEIGHTS.length - 1]
  );
}

/** Tempo em que um clique ainda era para o cartão anterior. */
const CLICK_DELAY = 500;

/** Texto e botões do cartão. `children` fica na linha dos botões. */
export function CardBody({
  card,
  expanded,
  onAction,
  onHeight,
  children,
}: {
  card: Card;
  expanded: boolean;
  onAction: (id: string) => void;
  /** A altura da ilha aberta para o conteúdo caber. */
  onHeight: (height: number) => void;
  children?: ReactNode;
}) {
  const textRef = useRef<HTMLDivElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);
  const changedAt = useRef(0);

  useEffect(() => {
    changedAt.current = performance.now();
  }, [card.id]);

  // Também muda sozinho, enquanto a resposta chega.
  useEffect(() => {
    const content = contentRef.current;
    if (!content) return;
    const observer = new ResizeObserver(() =>
      onHeight(heightFor(content.offsetHeight)),
    );
    observer.observe(content);
    return () => observer.disconnect();
  }, [onHeight]);

  // Ao abrir ou mudar de assunto, a leitura começa do início; em `col-reverse`, o topo é negativo.
  useEffect(() => {
    const element = textRef.current;
    if (expanded && element) element.scrollTop = -element.scrollHeight;
  }, [expanded, card.id]);

  return (
    <div
      inert={!expanded}
      className="island-content flex flex-col justify-between gap-2 px-3 pb-3"
    >
      {/* `col-reverse` acompanha o fim do texto, a não ser que se role para cima. */}
      <div
        ref={textRef}
        className="app-scrollbar flex min-h-0 island-scroll flex-1 scroll-fade scroll-fade-4 flex-col-reverse"
      >
        <div ref={contentRef} className="mb-auto w-full min-w-0">
          {card.media ? (
            <MediaDetails media={card.media} />
          ) : card.chat ? (
            <ChatExchange chat={card.chat} />
          ) : (
            <p className="text-[13px] leading-[18px] break-words whitespace-pre-wrap select-text">
              {card.text}
            </p>
          )}
        </div>
      </div>

      <div className="flex items-center justify-end gap-2">
        {children}
        {card.actions.map((action) => {
          const Icon = action.icon && BUTTON_ICONS[action.icon];
          return (
            <Button
              key={action.id}
              size={Icon ? "icon-sm" : "sm"}
              variant={
                action.primary ? "default" : Icon ? "ghost" : "outline"
              }
              disabled={action.disabled}
              aria-label={Icon && action.label}
              title={Icon && action.label}
              onClick={() => {
                if (performance.now() - changedAt.current < CLICK_DELAY) return;
                onAction(action.id);
              }}
            >
              {Icon ? <Icon className="fill-current" /> : action.label}
            </Button>
          );
        })}
      </div>
    </div>
  );
}
