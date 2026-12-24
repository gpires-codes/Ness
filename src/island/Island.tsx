import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { invoke } from "@tauri-apps/api/core";
import { ArrowUp } from "lucide-react";
import { useTranslation } from "react-i18next";

import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupInput,
} from "@/components/ui/input-group";
import {
  onIslandState,
  requestFromIsland,
  type IslandState,
} from "@/core/island";
import { cn } from "@/lib/utils";

import { chatCard, OPEN_APP_ACTION } from "./card";
import { CardBody, CardHeader } from "./CardView";

const THEMES = ["light", "dark", "glass"] as const;
type IslandTheme = (typeof THEMES)[number];

export function Island() {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);
  const [theme, setTheme] = useState<IslandTheme>("dark");
  const [chat, setChat] = useState<IslandState>({ status: "idle", reply: "" });
  const card = chatCard(chat, t);

  useEffect(() => onIslandState(setChat), []);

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

  function openApp() {
    requestFromIsland({ type: "open" });
    // O erro já vai ser visto no app; sem isto, a ilha não abriria mais até a
    // próxima mensagem.
    if (chat.status === "error") setChat({ status: "idle", reply: "" });
  }

  function handleHeaderClick() {
    if (!expanded && chat.status === "error") openApp();
    else changeExpanded(!expanded);
  }

  return (
    <div className="flex justify-center">
      <div
        data-theme={theme}
        data-expanded={expanded}
        className={cn(
          "island relative overflow-clip text-sm select-none",
          theme !== "light" && "dark",
        )}
      >
        <CardHeader
          card={card}
          expanded={expanded}
          onClick={handleHeaderClick}
        />
        <CardBody
          card={card}
          expanded={expanded}
          onAction={(id) => {
            if (id === OPEN_APP_ACTION) openApp();
          }}
        >
          <MessageField
            focused={expanded}
            busy={chat.status === "thinking" || chat.status === "responding"}
          />

          {/* Provisório: o tema vai para as configurações. */}
          <div className="absolute -top-5.5 left-3 flex gap-1.5">
            {THEMES.map((option) => (
              <button
                key={option}
                type="button"
                title={option}
                aria-label={option}
                aria-pressed={option === theme}
                className={cn(
                  "size-3 rounded-full border border-foreground/40 aria-pressed:ring-2 aria-pressed:ring-ring",
                  option === "light" && "bg-white",
                  option === "dark" && "bg-black",
                )}
                onClick={() => setTheme(option)}
              />
            ))}
          </div>
        </CardBody>
      </div>
    </div>
  );
}

/** Durante uma resposta dá para escrever a próxima mensagem, mas não enviar. */
function MessageField({ focused, busy }: { focused: boolean; busy: boolean }) {
  const { t } = useTranslation();
  const [draft, setDraft] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const blocked = busy || !draft.trim();

  useEffect(() => {
    // Sem `preventScroll`, a página rolaria até o campo no meio da animação.
    if (focused) inputRef.current?.focus({ preventScroll: true });
  }, [focused]);

  function send(event: FormEvent) {
    event.preventDefault();
    if (blocked) return;
    requestFromIsland({ type: "send", text: draft });
    setDraft("");
  }

  return (
    <form className="min-w-0 flex-1" onSubmit={send}>
      <InputGroup className="h-7 has-[[data-slot=input-group-control]:focus-visible]:ring-0">
        <InputGroupInput
          ref={inputRef}
          value={draft}
          placeholder={t("chat.placeholder")}
          aria-label={t("chat.placeholder")}
          className="h-full text-xs md:text-xs"
          onChange={(event) => setDraft(event.target.value)}
        />
        <InputGroupAddon align="inline-end">
          <InputGroupButton
            type="submit"
            size="icon-xs"
            variant="default"
            className="size-5 aria-disabled:opacity-50"
            aria-label={t("island.send")}
            aria-disabled={blocked}
          >
            <ArrowUp strokeWidth={2.5} />
          </InputGroupButton>
        </InputGroupAddon>
      </InputGroup>
    </form>
  );
}
