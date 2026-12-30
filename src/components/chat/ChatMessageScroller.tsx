import { cn } from "cn";
import { Copy, Loader } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import type { RunningAction } from "@/core/actions";
import {
  shouldShowThinkingLoader,
  type ChatTurn,
  type TurnBlock,
} from "@/core/chat";
import { withRunningAction } from "@/core/turns";

import {
  MessageScroller,
  MessageScrollerButton,
  MessageScrollerContent,
  MessageScrollerItem,
  MessageScrollerProvider,
  MessageScrollerViewport,
} from "@/components/ui/message-scroller";
import {
  Message,
  MessageContent,
  MessageFooter,
  MessageHeader,
} from "@/components/ui/message";
import { Button } from "@/components/ui/button";

import { ActionTrace } from "./ActionTrace";
import { Markdown } from "./Markdown";

interface Props {
  messages: ChatTurn[];
  emptyMessage: string;
  isLoading: boolean;
  runningAction: RunningAction | null;
}

function Bubble({
  isUser = false,
  children,
}: {
  isUser?: boolean;
  children: ReactNode;
}) {
  return (
    <div
      data-slot="message-bubble"
      className={cn(
        "glass p-2 rounded-lg max-w-[80%] w-fit",
        isUser && "bg-background",
      )}
    >
      {children}
    </div>
  );
}

/** A resposta em ordem: textos em balões e ações em linhas. */
function ReplyBlocks({
  blocks,
  isResponding,
}: {
  blocks: TurnBlock[];
  isResponding: boolean;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-3">
      {blocks.map((block, index) =>
        block.type === "text" ? (
          <Bubble key={index}>
            <Markdown
              text={block.text}
              isWriting={isResponding && index === blocks.length - 1}
            />
          </Bubble>
        ) : (
          <ActionTrace
            key={index}
            steps={block.steps}
            isResponding={isResponding}
          />
        ),
      )}
    </div>
  );
}

export function ChatMessageScroller({
  messages,
  emptyMessage,
  isLoading,
  runningAction,
}: Props) {
  const { t } = useTranslation();
  const showThinkingLoader = shouldShowThinkingLoader(messages, isLoading);
  let lastUserIndex = -1;
  for (let index = 0; index < messages.length; index += 1) {
    if (messages[index].role === "user") lastUserIndex = index;
  }
  const reply = messages.slice(lastUserIndex + 1);
  const pendingAssistant = reply.find(
    (message) => message.role === "assistant",
  );
  const lastReply = reply.at(-1);
  /** Antes da primeira mensagem da resposta, a ação aparece sozinha. */
  const firstBlocks = lastReply ? [] : withRunningAction([], runningAction);
  const isEmpty = messages.length === 0 && !showThinkingLoader;

  return (
    <MessageScrollerProvider>
      {isEmpty ? (
        <p className="text-sm text-muted-foreground" aria-live="polite">
          {emptyMessage}
        </p>
      ) : (
        <MessageScroller>
          <MessageScrollerViewport
            className={cn("app-scrollbar scroll-fade-8")}
          >
            <MessageScrollerContent>
              {messages.map((message, index) => {
                const isUser = message.role === "user";
                const blocks = withRunningAction(
                  message.blocks,
                  message === lastReply ? runningAction : null,
                );
                const hasText =
                  isUser || blocks.some((block) => block.type === "text");
                return (
                  <MessageScrollerItem
                    key={message.id}
                    messageId={message.id}
                    // Só a última: a biblioteca rola até a primeira que ainda
                    // não conhece, e em uma conversa salva seria a do topo.
                    scrollAnchor={index === lastUserIndex}
                  >
                    {isUser || blocks.length > 0 ? (
                      <Message
                        className="group/message"
                        align={isUser ? "end" : "start"}
                      >
                        <MessageContent className="gap-1">
                          <MessageHeader></MessageHeader>
                          {isUser ? (
                            <Bubble isUser>
                              <Markdown text={message.content} />
                            </Bubble>
                          ) : (
                            <ReplyBlocks
                              blocks={blocks}
                              isResponding={isLoading && index > lastUserIndex}
                            />
                          )}

                          {hasText && (
                            <MessageFooter className="p-0 opacity-0 transition-opacity group-hover/message:opacity-100 group-focus-within/message:opacity-100">
                              <Button
                                className="size-6"
                                variant="ghost"
                                size="icon-xs"
                                onClick={() => {
                                  navigator.clipboard.writeText(
                                    message.content,
                                  );
                                }}
                              >
                                <Copy />
                              </Button>
                            </MessageFooter>
                          )}
                        </MessageContent>
                      </Message>
                    ) : showThinkingLoader &&
                      message.id === pendingAssistant?.id ? (
                      <Loader className="w-4 h-4 animate-spin shimmer text-muted-foreground" />
                    ) : null}
                    {message.interrupted && (
                      <p className="mt-1 text-xs text-muted-foreground">
                        {t("chat.interrupted")}
                      </p>
                    )}
                  </MessageScrollerItem>
                );
              })}
              {showThinkingLoader && !pendingAssistant && (
                <MessageScrollerItem
                  key={`thinking-${messages[lastUserIndex]?.id ?? "chat"}`}
                  messageId={`thinking-${messages[lastUserIndex]?.id ?? "chat"}`}
                  scrollAnchor={false}
                >
                  {firstBlocks.length > 0 ? (
                    <ReplyBlocks blocks={firstBlocks} isResponding />
                  ) : (
                    <Loader className="w-4 h-4 animate-spin shimmer text-muted-foreground" />
                  )}
                </MessageScrollerItem>
              )}
            </MessageScrollerContent>
          </MessageScrollerViewport>
          <MessageScrollerButton />
        </MessageScroller>
      )}
    </MessageScrollerProvider>
  );
}
