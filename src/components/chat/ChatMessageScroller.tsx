import { cn } from "cn";
import { Copy } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import type { ChatTurn, TurnBlock } from "@/core/chat";
import type { ChatStatus } from "@/core/turns";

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
import { StatusLine } from "./StatusLine";

interface Props {
  messages: ChatTurn[];
  emptyMessage: string;
  /** O que a Ness está fazendo, ou null se não está respondendo. */
  status: ChatStatus | null;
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
  status,
}: Props) {
  const { t } = useTranslation();
  let lastUserIndex = -1;
  for (let index = 0; index < messages.length; index += 1) {
    if (messages[index].role === "user") lastUserIndex = index;
  }
  const isEmpty = messages.length === 0 && !status;
  const statusId = `status-${messages[lastUserIndex]?.id ?? "chat"}`;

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
                const { blocks } = message;
                // Ainda vazia, ela só abriria um espaço.
                if (!isUser && blocks.length === 0 && !message.interrupted) {
                  return null;
                }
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
                    {(isUser || blocks.length > 0) && (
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
                              isResponding={status !== null && index > lastUserIndex}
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
                    )}
                    {message.interrupted && (
                      <p className="mt-1 text-xs text-muted-foreground">
                        {t("chat.interrupted")}
                      </p>
                    )}
                  </MessageScrollerItem>
                );
              })}
              {status && (
                <MessageScrollerItem
                  key={statusId}
                  messageId={statusId}
                  scrollAnchor={false}
                >
                  <StatusLine status={status} />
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
