import { useEffect } from "react";
import { SquarePen } from "lucide-react";
import { useTranslation } from "react-i18next";

import { createFileRoute } from "@tanstack/react-router";

import {
  ChatInput,
  ConfirmationPrompt,
  RunningActionPanel,
  SelectModelButton,
} from "@/components/chat";
import { ChatMessageScroller } from "@/components/chat/ChatMessageScroller";
import { useChatSession } from "@/components/chat/ChatSession";
import { DueReminders } from "@/components/reminders/DueReminders";
import { Button } from "@/components/ui/button";

export const Route = createFileRoute("/")({
  component: Index,
});

function Index() {
  const { t } = useTranslation();
  const chat = useChatSession();
  const { confirmation, loadModels } = chat;
  const busy = chat.isLoading || chat.isOpening;
  const disabled = busy || chat.models.length === 0;

  useEffect(() => {
    void loadModels();
  }, [loadModels]);

  return (
    <main className="mx-auto flex h-full w-full max-w-3xl flex-col justify-center py-6">
      <ChatMessageScroller
        key={chat.conversationId}
        messages={chat.messages}
        emptyMessage={chat.isOpening ? "" : t("chat.empty")}
        isLoading={chat.isLoading}
      />

      {confirmation && (
        <ConfirmationPrompt
          confirmation={confirmation}
          onAnswer={(approved) => void chat.confirm(confirmation.id, approved)}
        />
      )}

      <DueReminders />

      {chat.runningAction && (
        <RunningActionPanel action={chat.runningAction} onStop={chat.stop} />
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
        <Button
          variant="ghost"
          disabled={busy || chat.messages.length === 0}
          onClick={chat.newConversation}
        >
          <SquarePen />
          {t("chat.new")}
        </Button>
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
        disabled={disabled}
      />
    </main>
  );
}
