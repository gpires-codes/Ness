import { useCallback, useEffect, useState } from "react";
import { invoke } from "@tauri-apps/api/core";

import { cn } from "@/lib/utils";

const THEMES = ["light", "dark", "glass"] as const;
type IslandTheme = (typeof THEMES)[number];

/** Protótipo: valida janela, animação e temas. Ainda sem o chat. */
export function Island() {
  const [expanded, setExpanded] = useState(false);
  const [theme, setTheme] = useState<IslandTheme>("dark");

  const changeExpanded = useCallback((next: boolean) => {
    setExpanded(next);
    invoke("set_island_expanded", { expanded: next }).catch(console.error);
  }, []);

  useEffect(() => {
    invoke("set_island_glass", { glass: theme === "glass" }).catch(
      console.error,
    );
  }, [theme]);

  useEffect(() => {
    if (!expanded) return;
    const collapse = () => changeExpanded(false);
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") collapse();
    };
    window.addEventListener("blur", collapse);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("blur", collapse);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [expanded, changeExpanded]);

  return (
    <div className="flex justify-center">
      <div
        data-theme={theme}
        data-expanded={expanded}
        className={cn(
          "island relative overflow-hidden text-sm select-none",
          theme !== "light" && "dark",
        )}
      >
        <button
          type="button"
          aria-expanded={expanded}
          className="flex h-8 w-full items-center justify-center gap-2 outline-none"
          onClick={() => changeExpanded(!expanded)}
        >
          <span className="size-2 rounded-full bg-emerald-500" />
          Ness
        </button>

        <div
          inert={!expanded}
          className="island-content flex items-center justify-center gap-2"
        >
          {THEMES.map((option) => (
            <button
              key={option}
              type="button"
              aria-pressed={option === theme}
              className="rounded-md border px-3 py-1 aria-pressed:bg-primary aria-pressed:text-primary-foreground"
              onClick={() => setTheme(option)}
            >
              {option}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
