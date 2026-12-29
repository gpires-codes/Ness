import { useEffect, useState, type MouseEvent } from "react";
import { PanelLeftClose, Trash } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import type { ConversationSummary } from "@/core/conversations";
import { useSetting } from "@/core/settings/SettingsProvider";
import { cn } from "@/lib/utils";

import { useChatSession } from "./ChatSession";

const CONFIRM_TIMEOUT_MS = 4000;

/** As conversas salvas. Em janela estreita, fica por cima do chat. */
export function ConversationSidebar({
  onOpened,
  onClose,
}: {
  onOpened: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const {
    conversations,
    conversationId,
    isLoading,
    isOpening,
    openConversation,
    removeConversation,
  } = useChatSession();
  const saving = useSetting<boolean>("saveConversations");
  const busy = isLoading || isOpening;

  return (
    <>
      <div
        aria-hidden
        className="absolute inset-0 z-10 bg-background/60 md:hidden"
        onClick={onClose}
      />
      <nav
        aria-label={t("conversations.title")}
        className="glass m-2 flex w-60 shrink-0 flex-col rounded-xl border text-sm max-md:absolute max-md:inset-y-0 max-md:left-0 max-md:z-20 max-md:bg-popover"
      >
        <header className="flex items-center justify-between p-2 pl-4">
          <h2 className="font-medium">{t("conversations.title")}</h2>
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label={t("conversations.hide")}
            title={t("conversations.hide")}
            onClick={onClose}
          >
            <PanelLeftClose />
          </Button>
        </header>

        {!saving && (
          <p className="px-4 pb-2 text-xs text-muted-foreground">
            {t("conversations.notSaving")}
          </p>
        )}
        {conversations.length === 0 && !isOpening && (
          <p className="px-4 pb-2 text-xs text-muted-foreground">
            {t("conversations.empty")}
          </p>
        )}

        <ul className="app-scrollbar min-h-0 flex-1 space-y-0.5 px-2 pb-2">
          {conversations.map((conversation) => {
            const current = conversation.id === conversationId;
            return (
              <ConversationItem
                key={conversation.id}
                conversation={conversation}
                current={current}
                canOpen={!busy}
                // Apagar a que está respondendo interromperia a resposta.
                canRemove={!current || !busy}
                onOpen={() => {
                  openConversation(conversation.id);
                  onOpened();
                }}
                onRemove={() => removeConversation(conversation.id)}
              />
            );
          })}
        </ul>
      </nav>
    </>
  );
}

function ConversationItem({
  conversation,
  current,
  canOpen,
  canRemove,
  onOpen,
  onRemove,
}: {
  conversation: ConversationSummary;
  current: boolean;
  canOpen: boolean;
  canRemove: boolean;
  onOpen: () => void;
  onRemove: () => void;
}) {
  const { t } = useTranslation();
  const [confirming, setConfirming] = useState(false);
  const title = conversation.title || t("conversations.untitled");
  const removeLabel = t(
    confirming ? "conversations.confirmRemove" : "conversations.remove",
  );

  // A confirmação expira sozinha para não ficar armada à espera de um clique.
  useEffect(() => {
    if (!confirming) return;
    const timeout = setTimeout(() => setConfirming(false), CONFIRM_TIMEOUT_MS);
    return () => clearTimeout(timeout);
  }, [confirming]);

  function handleRemoveClick(event: MouseEvent) {
    if (event.detail > 1) return; // clique duplo não vale como confirmação
    setConfirming(!confirming);
    if (confirming) onRemove();
  }

  return (
    <li
      className={cn(
        "group/conversation flex items-center rounded-lg pr-1 hover:bg-muted/50",
        current && "bg-muted/70",
      )}
    >
      <button
        type="button"
        className="min-w-0 flex-1 truncate rounded-lg px-2 py-1.5 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring/50 disabled:opacity-50 aria-[current]:opacity-100"
        title={title}
        aria-current={current || undefined}
        disabled={current || !canOpen}
        onClick={onOpen}
      >
        {title}
      </button>
      <Button
        variant={confirming ? "destructive" : "ghost"}
        size={confirming ? "xs" : "icon-xs"}
        className={cn(
          !confirming &&
            "opacity-0 group-hover/conversation:opacity-100 focus-visible:opacity-100",
        )}
        aria-label={`${removeLabel} ${title}`}
        title={removeLabel}
        disabled={!canRemove}
        onClick={handleRemoveClick}
        onBlur={() => setConfirming(false)}
      >
        {confirming ? removeLabel : <Trash />}
      </Button>
    </li>
  );
}
