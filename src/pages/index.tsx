import { useEffect } from "react";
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

export const Route = createFileRoute("/")({
  component: Index,
});

function Index() {
  const { t } = useTranslation();
  const chat = useChatSession();
  const { confirmation, loadModels } = chat;
  const disabled = chat.isLoading || chat.models.length === 0;

  useEffect(() => {
    void loadModels();
  }, [loadModels]);

  return (
    <main className="mx-auto flex h-full w-full max-w-3xl flex-col justify-center py-6">
      <ChatMessageScroller
        messages={chat.messages}
        emptyMessage={t("chat.empty")}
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

      <SelectModelButton
        model={chat.model}
        models={chat.models}
        setModel={chat.selectModel}
        disabled={disabled}
      />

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
