import { useCallback, useEffect, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";

import { cn } from "@/lib/utils";

const THEMES = ["light", "dark", "glass"] as const;
type IslandTheme = (typeof THEMES)[number];

const COLLAPSED = { width: 160, height: 32, radius: 16 };
const EXPANDED = { width: 380, height: 150, radius: 24 };
/** O Windows só arredonda o desfoque com este raio. */
const GLASS_RADIUS = 8;
const TRANSITION_MS = 200;

/** Protótipo: valida janela, redimensionamento e temas. Ainda sem o chat. */
export function Island() {
  const [expanded, setExpanded] = useState(false);
  const [theme, setTheme] = useState<IslandTheme>("dark");
  const shrinkTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const size = expanded ? EXPANDED : COLLAPSED;

  // A janela acompanha a ilha para não bloquear cliques ao redor: cresce antes
  // da animação e só encolhe quando ela termina.
  const resize = useCallback(
    async (nextExpanded: boolean) => {
      clearTimeout(shrinkTimer.current);
      const { width, height } = nextExpanded ? EXPANDED : COLLAPSED;
      const layout = () =>
        invoke("layout_island", { width, height, glass: theme === "glass" });

      if (nextExpanded || theme === "glass") {
        await layout();
        setExpanded(nextExpanded);
        return;
      }
      setExpanded(false);
      shrinkTimer.current = setTimeout(
        () => void layout().catch(console.error),
        TRANSITION_MS,
      );
    },
    [theme],
  );

  useEffect(() => {
    if (!expanded) return;
    const collapse = () => void resize(false).catch(console.error);
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") collapse();
    };
    window.addEventListener("blur", collapse);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("blur", collapse);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [expanded, resize]);

  async function selectTheme(next: IslandTheme) {
    await invoke("layout_island", {
      width: size.width,
      height: size.height,
      glass: next === "glass",
    });
    setTheme(next);
  }

  return (
    <div className="flex h-dvh justify-center">
      <div
        data-theme={theme}
        className={cn(
          "island flex flex-col overflow-hidden text-sm select-none",
          theme !== "light" && "dark",
        )}
        style={{
          width: size.width,
          height: size.height,
          borderRadius: theme === "glass" ? GLASS_RADIUS : size.radius,
        }}
      >
        <button
          type="button"
          aria-expanded={expanded}
          className="flex h-8 w-full shrink-0 items-center justify-center gap-2 outline-none"
          onClick={() => void resize(!expanded).catch(console.error)}
        >
          <span className="size-2 rounded-full bg-emerald-500" />
          Ness
        </button>

        {expanded && (
          <div className="flex flex-1 items-center justify-center gap-2">
            {THEMES.map((option) => (
              <button
                key={option}
                type="button"
                aria-pressed={option === theme}
                className="rounded-md border px-3 py-1 aria-pressed:bg-primary aria-pressed:text-primary-foreground"
                onClick={() => void selectTheme(option).catch(console.error)}
              >
                {option}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
