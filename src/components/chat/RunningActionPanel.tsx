import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { describeRunningAction, type RunningAction } from "@/core/actions";
import { cn } from "@/lib/utils";

/** Ação em andamento na janela do app; a ilha pode estar desligada. */
export function RunningActionPanel({
  action,
  onStop,
}: {
  action: RunningAction;
  onStop: () => void;
}) {
  const { t } = useTranslation();
  const { title, text } = describeRunningAction(action, t);
  const { progress } = action;

  return (
    <section
      aria-label={title}
      className="glass relative mb-3 flex items-center gap-3 overflow-hidden rounded-lg p-3 text-sm"
    >
      <div className="min-w-0 flex-1">
        <h2 className="font-medium tabular-nums">{title}</h2>
        {text && <p className="truncate text-muted-foreground">{text}</p>}
      </div>
      <Button size="sm" variant="outline" onClick={onStop}>
        {t("chat.stop")}
      </Button>
      <span
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={1}
        aria-valuenow={progress ?? undefined}
        className={cn(
          "absolute bottom-0 left-0 h-0.5 bg-emerald-500",
          progress === null && "motion-safe:animate-pulse",
        )}
        style={{ width: `${(progress ?? 1) * 100}%` }}
      />
    </section>
  );
}
