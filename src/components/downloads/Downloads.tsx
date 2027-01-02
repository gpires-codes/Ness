import { CircleCheck, Download, TriangleAlert } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import {
  downloadStatus,
  type Download as DownloadItem,
} from "@/core/downloads";

import { useDownloads } from "./DownloadsProvider";

function StateIcon({ state }: Pick<DownloadItem, "state">) {
  const className = "size-4 shrink-0";
  if (state === "failed") {
    return <TriangleAlert aria-hidden className={`${className} text-destructive`} />;
  }
  const Icon = state === "done" ? CircleCheck : Download;
  return <Icon aria-hidden className={`${className} text-emerald-500`} />;
}

function ProgressBar({ value, label }: { value: number; label: string }) {
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={1}
      aria-valuenow={value}
      className="mt-1.5 h-1 overflow-hidden rounded-full bg-foreground/10"
    >
      <div
        className="h-full bg-emerald-500"
        style={{ width: `${value * 100}%` }}
      />
    </div>
  );
}

/** Downloads em segundo plano, na janela do app; a ilha pode estar desligada. */
export function Downloads() {
  const { t } = useTranslation();
  const { downloads, failed, remove } = useDownloads();

  return (
    <>
      {downloads.length > 0 && (
        <section
          aria-label={t("download.title")}
          className="glass app-scrollbar mb-3 max-h-40 shrink-0 overflow-y-auto rounded-lg px-3 text-sm"
        >
          <ul className="divide-y divide-border">
            {downloads.map((download) => {
              const { id, name, state, progress } = download;
              const isRunning = state === "running";
              return (
                <li key={id} className="flex items-center gap-3 py-2">
                  <StateIcon state={state} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium" title={name}>
                      {name}
                    </p>
                    <p className="text-muted-foreground tabular-nums">
                      {downloadStatus(download, t)}
                    </p>
                    {isRunning && progress !== null && (
                      <ProgressBar value={progress} label={name} />
                    )}
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={(event) => {
                      // O 2º clique de um clique duplo cairia no seguinte.
                      if (event.detail <= 1) void remove(id);
                    }}
                  >
                    {t(isRunning ? "download.cancel" : "download.dismiss")}
                  </Button>
                </li>
              );
            })}
          </ul>
        </section>
      )}
      {failed && (
        <p className="mb-3 text-sm text-destructive" role="alert">
          {t("download.changeError")}
        </p>
      )}
    </>
  );
}
