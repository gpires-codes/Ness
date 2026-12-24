import { useEffect, useRef, type ReactNode } from "react";
import { ShieldQuestionMark, TriangleAlert } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import type { Card } from "./card";

function CardIcon({ card }: { card: Card }) {
  if (card.icon === "error") {
    return <TriangleAlert className="size-4 shrink-0 text-destructive" />;
  }
  if (card.icon === "question") {
    return (
      <ShieldQuestionMark className="size-4 shrink-0 text-amber-500 motion-safe:animate-pulse" />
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
      <span className="truncate">
        {(!expanded && card.summary) || card.title}
      </span>
      {card.progress !== undefined && <CardProgress value={card.progress} />}
    </button>
  );
}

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
            onClick={() => onAction(action.id)}
          >
            {action.label}
          </Button>
        ))}
      </div>
    </div>
  );
}
