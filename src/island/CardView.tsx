import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  AlarmClock,
  ShieldQuestionMark,
  Timer,
  TriangleAlert,
} from "lucide-react";

import { ActionIcon } from "@/components/ActionIcon";
import { Button } from "@/components/ui/button";
import type { Card } from "@/core/island";
import { cn } from "@/lib/utils";

import { formatCountdown } from "./countdown";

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
  if (card.icon !== "ness") return <ActionIcon name={card.icon} />;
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
  return (
    <button
      type="button"
      aria-expanded={expanded}
      className="relative flex h-8 w-full items-center justify-center gap-2 px-3 outline-none"
      onClick={onClick}
    >
      <CardIcon card={card} />
      {/*
        O limite deixa espaço para cinco pontinhos. Uma margem no botão também
        valeria no início da animação, cortando e empurrando o título.
      */}
      <span className="max-w-51 truncate tabular-nums">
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

/** Tempo em que um clique ainda era para o cartão anterior. */
const CLICK_DELAY = 500;

/** Texto e botões do cartão. `children` fica na linha dos botões. */
export function CardBody({
  card,
  expanded,
  onAction,
  children,
}: {
  card: Card;
  expanded: boolean;
  onAction: (id: string) => void;
  children?: ReactNode;
}) {
  const textRef = useRef<HTMLDivElement>(null);
  const changedAt = useRef(0);

  useEffect(() => {
    changedAt.current = performance.now();
  }, [card.id]);

  // Ao abrir ou mudar de assunto, a leitura começa do início; em `col-reverse`, o topo é negativo.
  useEffect(() => {
    const element = textRef.current;
    if (expanded && element) element.scrollTop = -element.scrollHeight;
  }, [expanded, card.id]);

  return (
    <div
      inert={!expanded}
      className="island-content flex flex-col justify-between px-3 pb-3"
    >
      {/*
        Quatro linhas inteiras. `col-reverse` acompanha o fim do texto, a não
        ser que se role para cima.
      */}
      <div ref={textRef} className="app-scrollbar flex h-16 flex-col-reverse">
        <p className="mb-auto text-xs leading-4 break-words whitespace-pre-wrap select-text">
          {card.text}
        </p>
      </div>

      <div className="flex items-center justify-end gap-2">
        {children}
        {card.actions.map((action) => (
          <Button
            key={action.id}
            size="sm"
            variant={action.primary ? "default" : "outline"}
            onClick={() => {
              if (performance.now() - changedAt.current < CLICK_DELAY) return;
              onAction(action.id);
            }}
          >
            {action.label}
          </Button>
        ))}
      </div>
    </div>
  );
}
