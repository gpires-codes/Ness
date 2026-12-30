import { memo } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkBreaks from "remark-breaks";

import type { Card } from "@/core/island";
import { markdownPlugins } from "@/core/markdown";

const PLUGINS = [...markdownPlugins, remarkBreaks];

/** A ilha não abre links, e uma imagem levaria dados embora ao carregar. */
const COMPONENTS: Components = {
  a: ({ children }) => <span className="underline">{children}</span>,
  img: ({ alt }) => alt,
  table: ({ children }) => (
    <div className="app-scrollbar">
      <table>{children}</table>
    </div>
  ),
};

const Markdown = memo(function Markdown({ text }: { text: string }) {
  return (
    <div className="message-text">
      <ReactMarkdown remarkPlugins={PLUGINS} components={COMPONENTS}>
        {text}
      </ReactMarkdown>
    </div>
  );
});

/** A última pergunta e a resposta a ela, em pouco espaço. */
export function ChatExchange({ chat }: { chat: NonNullable<Card["chat"]> }) {
  return (
    <div className="flex flex-col gap-2 select-text">
      {chat.question && (
        <div className="max-w-[85%] self-end rounded-lg bg-foreground/10 px-2 py-1 text-xs">
          {/* O corte fica dentro: no próprio balão, a margem mostraria parte da terceira linha. */}
          <p className="line-clamp-2 break-words whitespace-pre-line">
            {chat.question}
          </p>
        </div>
      )}
      {chat.reply.map((block, index) =>
        block.type === "text" ? (
          <Markdown key={index} text={block.text} />
        ) : (
          <p
            key={index}
            className="line-clamp-2 text-xs break-words text-muted-foreground"
          >
            {block.text}
          </p>
        ),
      )}
    </div>
  );
}
