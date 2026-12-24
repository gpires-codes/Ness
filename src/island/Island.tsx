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
import { useLanguage } from "@/core/i18n";
import {
  onIslandSettings,
  onIslandState,
  requestFromIsland,
  type IslandSettings,
  type IslandState,
} from "@/core/island";
import { useTheme } from "@/core/theme";

import { ALLOW_ACTION, chatCard, OPEN_APP_ACTION } from "./card";
import { CardBody, CardHeader } from "./CardView";

/** Espera as configurações, para não piscar com o tema errado ao iniciar. */
export function Island() {
  const [settings, setSettings] = useState<IslandSettings | null>(null);
  useEffect(() => onIslandSettings(setSettings), []);
  return settings && <IslandPanel settings={settings} />;
}

function IslandPanel({ settings }: { settings: IslandSettings }) {
  const { enabled, theme, language } = settings;
  const glass = theme === "glass";
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);
  const [chat, setChat] = useState<IslandState>({ status: "idle", reply: "" });
  const card = chatCard(chat, t);
  const confirming = chat.status === "confirming";

  useTheme(glass ? "dark" : theme);
  useLanguage(language);
  useEffect(() => onIslandState(setChat), []);

  const changeExpanded = useCallback((next: boolean) => {
    setExpanded(next);
    invoke("set_island_expanded", { expanded: next }).catch(console.error);
  }, []);

  useEffect(() => {
    invoke("set_island_appearance", { visible: enabled, glass }).catch(
      console.error,
    );
  }, [enabled, glass]);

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

  function handleAction(id: string) {
    if (id === OPEN_APP_ACTION) {
      openApp();
    } else if (chat.status === "confirming") {
      requestFromIsland({
        type: "confirm",
        id: chat.confirmation.id,
        approved: id === ALLOW_ACTION,
      });
    }
  }

  return (
    <div className="flex justify-center">
      <div
        data-glass={glass}
        data-expanded={expanded}
        className="island relative overflow-clip text-sm select-none"
      >
        <CardHeader
          card={card}
          expanded={expanded}
          onClick={handleHeaderClick}
        />
        <CardBody card={card} expanded={expanded} onAction={handleAction}>
          <MessageField
            hidden={confirming}
            focused={expanded && !confirming}
            busy={chat.status === "thinking" || chat.status === "responding"}
          />
        </CardBody>
      </div>
    </div>
  );
}

/**
 * Durante uma resposta dá para escrever a próxima mensagem, mas não enviar.
 * Escondido em vez de removido, para não perder o que já foi escrito.
 */
function MessageField({
  hidden,
  focused,
  busy,
}: {
  hidden: boolean;
  focused: boolean;
  busy: boolean;
}) {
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
    <form hidden={hidden} className="min-w-0 flex-1" onSubmit={send}>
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
