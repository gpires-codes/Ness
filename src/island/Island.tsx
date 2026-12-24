import { useCallback, useEffect, useState, type FormEvent } from "react";
import { invoke } from "@tauri-apps/api/core";

import {
  onIslandState,
  requestFromIsland,
  type IslandState,
} from "@/core/island";
import { cn } from "@/lib/utils";

const THEMES = ["light", "dark", "glass"] as const;
type IslandTheme = (typeof THEMES)[number];

/** Textos provisórios; os definitivos vão para `src/locales/`. */
function describe(state: IslandState): { title: string; text: string } {
  switch (state.status) {
    case "idle":
      return { title: "Ness", text: state.reply };
    case "thinking":
      return { title: "Pensando…", text: "" };
    case "responding":
      return { title: "Respondendo…", text: state.reply };
    case "error":
      return { title: "Erro", text: state.message };
  }
}

/** A janela, a animação e a conversa são definitivas; o conteúdo, provisório. */
export function Island() {
  const [expanded, setExpanded] = useState(false);
  const [theme, setTheme] = useState<IslandTheme>("dark");
  const [chat, setChat] = useState<IslandState>({ status: "idle", reply: "" });
  const [draft, setDraft] = useState("");
  const busy = chat.status === "thinking" || chat.status === "responding";
  const { title, text } = describe(chat);

  useEffect(() => onIslandState(setChat), []);

  function send(event: FormEvent) {
    event.preventDefault();
    if (busy || !draft.trim()) return;
    requestFromIsland({ type: "send", text: draft });
    setDraft("");
  }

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
          {title}
        </button>

        <div
          inert={!expanded}
          className="island-content flex flex-col gap-2 px-3 pb-3"
        >
          <p className="min-h-0 flex-1 overflow-y-auto text-xs whitespace-pre-wrap">
            {text}
          </p>
          <form onSubmit={send}>
            <input
              value={draft}
              placeholder="Mensagem"
              aria-label="Mensagem"
              className="w-full rounded-md border bg-transparent px-2 py-1 outline-none"
              onChange={(event) => setDraft(event.target.value)}
            />
          </form>
          <div className="flex gap-2 text-xs">
            {THEMES.map((option) => (
              <button
                key={option}
                type="button"
                aria-pressed={option === theme}
                className="rounded-md border px-2 py-0.5 aria-pressed:bg-primary aria-pressed:text-primary-foreground"
                onClick={() => setTheme(option)}
              >
                {option}
              </button>
            ))}
            <button
              type="button"
              className="ml-auto rounded-md border px-2 py-0.5"
              onClick={() => requestFromIsland({ type: "open" })}
            >
              Abrir app
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
