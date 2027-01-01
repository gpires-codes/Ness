import {
  useCallback,
  useEffect,
  useReducer,
  useRef,
  useState,
  type CSSProperties,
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
  CHAT_CARD,
  onIslandCards,
  onIslandSettings,
  onIslandVisible,
  OPEN_APP_ACTION,
  requestFromIsland,
  type IslandSettings,
} from "@/core/island";
import { useTheme } from "@/core/theme";

import { CardBody, CardDots, CardHeader } from "./CardView";
import { initialPanel, isNew, shownCard, updatePanel } from "./panel";

/** Espera as configurações, para não piscar com o tema errado ao iniciar. */
export function Island() {
  const [settings, setSettings] = useState<IslandSettings | null>(null);
  useEffect(() => onIslandSettings(setSettings), []);
  return settings && <IslandPanel settings={settings} />;
}

function IslandPanel({ settings }: { settings: IslandSettings }) {
  const { enabled, theme, language } = settings;
  const glass = theme === "glass";
  const [panel, dispatch] = useReducer(updatePanel, initialPanel);
  const expanded = panel.open !== null;
  const [openHeight, setOpenHeight] = useState(150);
  const [visible, setVisible] = useState(true);
  const card = shownCard(panel);

  useTheme(glass ? "dark" : theme);
  useLanguage(language);
  useEffect(
    () => onIslandCards((cards) => dispatch({ type: "cards", cards })),
    [],
  );

  const changeExpanded = useCallback((next: boolean) => {
    dispatch({ type: next ? "expand" : "collapse" });
  }, []);

  useEffect(() => onIslandVisible(setVisible), []);

  useEffect(() => {
    invoke("set_island_height", { height: expanded ? openHeight : null }).catch(
      console.error,
    );
  }, [expanded, openHeight]);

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

  function runAction(action: string) {
    requestFromIsland({ type: "action", card: card.id, action });
  }

  function handleHeaderClick() {
    // Um erro se resolve no app, então o clique já vai direto para lá.
    if (!expanded && card.icon === "error") runAction(OPEN_APP_ACTION);
    else changeExpanded(!expanded);
  }

  return (
    <div className="flex justify-center">
      <div
        data-glass={glass}
        data-expanded={expanded}
        data-visible={visible}
        style={{ "--open-height": `${openHeight}px` } as CSSProperties}
        className="island relative overflow-clip text-sm select-none"
      >
        <CardHeader
          card={card}
          expanded={expanded}
          onClick={handleHeaderClick}
        />
        {expanded && panel.cards.length > 1 && (
          <CardDots
            cards={panel.cards}
            shown={card}
            isNew={(other) => isNew(panel, other)}
            onShow={(id) => dispatch({ type: "show", card: id })}
          />
        )}
        <CardBody
          card={card}
          expanded={expanded}
          onAction={runAction}
          onHeight={setOpenHeight}
        >
          <MessageField
            hidden={!card.message}
            focused={expanded && card.message !== undefined}
            busy={card.message === "busy"}
            // A mídia também tem o campo; a resposta aparece na conversa.
            onSend={() => dispatch({ type: "show", card: CHAT_CARD })}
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
  onSend,
}: {
  hidden: boolean;
  focused: boolean;
  busy: boolean;
  onSend: () => void;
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
    onSend();
  }

  return (
    <form hidden={hidden} className="min-w-0 flex-1" onSubmit={send}>
      <InputGroup className="h-7 has-[[data-slot=input-group-control]:focus-visible]:ring-0">
        <InputGroupInput
          ref={inputRef}
          value={draft}
          autoComplete="off"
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
