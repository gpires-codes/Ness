import { useEffect, useState } from "react";
import { HatGlasses, PanelLeft, SquarePen } from "lucide-react";
import { useTranslation } from "react-i18next";

import { createFileRoute } from "@tanstack/react-router";

import {
  ChatInput,
  ConfirmationPrompt,
  ControlNotice,
  SelectModelButton,
} from "@/components/chat";
import { ChatMessageScroller } from "@/components/chat/ChatMessageScroller";
import { useChatSession } from "@/components/chat/ChatSession";
import { ConversationSidebar } from "@/components/chat/ConversationSidebar";
import { Downloads } from "@/components/downloads/Downloads";
import { DueReminders } from "@/components/reminders/DueReminders";
import { Button } from "@/components/ui/button";
import { isControlling } from "@/core/actions";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/")({
  component: Index,
});

const SIDEBAR_KEY = "conversationsSidebar";
/** Abaixo disso a barra cobre o chat, como em `max-md`. */
const isNarrow = () => window.innerWidth < 768;

/** Lembra se a barra estava aberta; em janela estreita, começa fechada. */
function useSidebarOpen() {
  const [open, setOpen] = useState(
    () => !isNarrow() && localStorage.getItem(SIDEBAR_KEY) !== "closed",
  );
  function change(next: boolean) {
    setOpen(next);
    if (!isNarrow()) {
      localStorage.setItem(SIDEBAR_KEY, next ? "open" : "closed");
    }
  }
  return [open, change] as const;
}

function Index() {
  const { t } = useTranslation();
  const chat = useChatSession();
  const { confirmation, loadModels } = chat;
  const [sidebarOpen, setSidebarOpen] = useSidebarOpen();
  const busy = chat.isLoading || chat.isOpening;
  const { isAnonymous } = chat;
  const isEmpty = chat.messages.length === 0;
  const disabled = busy || chat.models.length === 0;

  useEffect(() => {
    void loadModels();
  }, [loadModels]);

  return (
    <div className="relative flex h-full">
      {sidebarOpen && (
        <ConversationSidebar
          onOpened={() => isNarrow() && setSidebarOpen(false)}
          onClose={() => setSidebarOpen(false)}
        />
      )}

      <main className="mx-auto flex h-full w-full min-w-0 max-w-[50rem] flex-col justify-center px-4 py-6">
        <ChatMessageScroller
          key={chat.conversationId}
          messages={chat.messages}
          emptyMessage={
            chat.isOpening
              ? ""
              : t(isAnonymous ? "chat.anonymousEmpty" : "chat.empty")
          }
          status={chat.status}
        />

        {confirmation && (
          <ConfirmationPrompt
            confirmation={confirmation}
            onAnswer={(approved) => void chat.confirm(confirmation.id, approved)}
          />
        )}

        <DueReminders />

        <Downloads />

        {chat.runningAction && isControlling(chat.runningAction) && (
          <ControlNotice />
        )}

        {chat.error && (
          <p className="mb-3 text-sm text-destructive" role="alert">
            {chat.error}
          </p>
        )}

        {chat.storageError && (
          <p className="mb-3 text-sm text-destructive" role="alert">
            {chat.storageError}
          </p>
        )}

        <div className="mb-2 flex items-center justify-between gap-2">
          <div className="flex items-center gap-1">
            {!sidebarOpen && (
              <Button
                variant="ghost"
                size="icon"
                aria-label={t("conversations.show")}
                title={t("conversations.show")}
                onClick={() => setSidebarOpen(true)}
              >
                <PanelLeft />
              </Button>
            )}
            <Button
              variant="ghost"
              disabled={busy || (isEmpty && !isAnonymous)}
              onClick={() => chat.newConversation()}
            >
              <SquarePen />
              {t("chat.new")}
            </Button>
            <Button
              variant="ghost"
              size={isAnonymous ? "default" : "icon"}
              className={cn(isAnonymous && "bg-muted")}
              aria-label={t("chat.anonymous")}
              aria-pressed={isAnonymous}
              title={t(isAnonymous ? "chat.anonymousLeave" : "chat.anonymous")}
              disabled={busy}
              onClick={() => chat.newConversation({ anonymous: !isAnonymous })}
            >
              <HatGlasses />
              {isAnonymous && t("chat.anonymousShort")}
            </Button>
          </div>
          <SelectModelButton
            model={chat.model}
            models={chat.models}
            setModel={chat.selectModel}
            disabled={disabled}
          />
        </div>

        <ChatInput
          draft={chat.draft}
          setDraft={chat.setDraft}
          onSend={(text) => {
            chat.setDraft("");
            void chat.sendMessage(text);
          }}
          onStop={chat.canStop ? chat.stop : undefined}
          disabled={disabled}
        />
      </main>
    </div>
  );
}
