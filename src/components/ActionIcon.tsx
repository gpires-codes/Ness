import {
  AppWindow,
  Download,
  FileText,
  Globe,
  MousePointerClick,
  Rocket,
  Sparkles,
  Volume2,
} from "lucide-react";

import type { ActionIconName } from "@/core/actions";
import { cn } from "@/lib/utils";

const ICONS = {
  download: Download,
  website: Globe,
  file: FileText,
  app: Rocket,
  window: AppWindow,
  sound: Volume2,
  control: MousePointerClick,
};

/** Ícone de uma ação: em andamento, colorido; na conversa, da cor do texto. */
export function ActionIcon({
  name,
  isRunning = true,
}: {
  /** Uma ação sem ícone próprio usa um genérico. */
  name: ActionIconName | undefined;
  isRunning?: boolean;
}) {
  const Icon = name ? ICONS[name] : Sparkles;
  return (
    <Icon
      aria-hidden
      className={cn(
        "size-4 shrink-0",
        isRunning && "text-emerald-500 motion-safe:animate-pulse",
      )}
    />
  );
}
