import {
  AppWindow,
  Download,
  FileText,
  Globe,
  MousePointerClick,
  Rocket,
  Volume2,
} from "lucide-react";

import type { ActionIconName } from "@/core/actions";

const ICONS = {
  download: Download,
  website: Globe,
  file: FileText,
  app: Rocket,
  window: AppWindow,
  sound: Volume2,
  control: MousePointerClick,
};

/** Ícone de uma ação em andamento, na ilha e na janela do app. */
export function ActionIcon({ name }: { name: ActionIconName }) {
  const Icon = ICONS[name];
  return (
    <Icon
      aria-hidden
      className="size-4 shrink-0 text-emerald-500 motion-safe:animate-pulse"
    />
  );
}
