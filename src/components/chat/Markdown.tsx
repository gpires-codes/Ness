import type { Element, ElementContent } from "hast";
import { Check, Copy } from "lucide-react";
import { memo, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkBreaks from "remark-breaks";

import { Button } from "@/components/ui/button";
import { hiddenHost, isWebAddress, openLink } from "@/core/links";
import { completeMarkdown, markdownPlugins } from "@/core/markdown";

const PLUGINS = [...markdownPlugins, remarkBreaks];

function textOf(node: ElementContent | undefined): string {
  if (node?.type === "text") return node.value;
  if (node?.type !== "element") return "";
  if (node.tagName === "img") return String(node.properties.alt ?? "");
  return node.children.map(textOf).join("");
}

function ChatLink({ url, name }: { url: string; name: string }) {
  const label = name.trim() || url;
  const host = hiddenHost({ label, url });
  const open = () => void openLink(url).catch(console.error);
  return (
    // `bdi`: um nome escrito da direita para a esquerda não embaralha o site.
    <>
      {/* Sem `href`: o botão do meio do mouse abriria outra janela do app. */}
      <a
        role="link"
        tabIndex={0}
        title={url}
        className="cursor-pointer text-emerald-600 underline underline-offset-2 hover:opacity-80 dark:text-emerald-400"
        onClick={open}
        onKeyDown={(event) => {
          if (event.key === "Enter") open();
        }}
      >
        <bdi>{label}</bdi>
      </a>
      {host && (
        <bdi className="text-muted-foreground">
          {" ("}
          {host})
        </bdi>
      )}
    </>
  );
}

function CodeBlock({ node }: { node: Element | undefined }) {
  const { t } = useTranslation();
  const [copied, setCopied] = useState(false);
  const code = textOf(node).replace(/\n$/, "");
  const label = t(copied ? "chat.copied" : "chat.copyCode");

  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 2_000);
    return () => clearTimeout(timer);
  }, [copied]);

  return (
    <div data-slot="code-block" className="relative">
      <pre className="app-scrollbar">
        <code>{code}</code>
      </pre>
      <Button
        className="absolute top-1 right-1 size-6"
        variant="ghost"
        size="icon-xs"
        aria-label={label}
        title={label}
        onClick={() => {
          navigator.clipboard
            .writeText(code)
            .then(() => setCopied(true))
            .catch(console.error);
        }}
      >
        {copied ? <Check /> : <Copy />}
      </Button>
    </div>
  );
}

const COMPONENTS: Components = {
  a: ({ node, href, children }) =>
    isWebAddress(href) ? (
      <ChatLink url={href} name={textOf(node)} />
    ) : (
      <>{children}</>
    ),
  // Nunca carregada: o endereço levaria dados embora sem ninguém clicar.
  img: ({ src, alt }) =>
    isWebAddress(src) ? (
      <ChatLink url={src} name={alt ?? ""} />
    ) : (
      <>{alt}</>
    ),
  pre: ({ node }) => <CodeBlock node={node} />,
  table: ({ children }) => (
    <div className="app-scrollbar">
      <table>{children}</table>
    </div>
  ),
};

/**
 * Texto formatado de uma mensagem. HTML aparece como texto. `memo`: a conversa
 * inteira é desenhada de novo a cada pedaço da resposta.
 */
export const Markdown = memo(function Markdown({
  text,
  isWriting = false,
}: {
  text: string;
  /** O fim do texto ainda está chegando. */
  isWriting?: boolean;
}) {
  return (
    <div className="message-text">
      <ReactMarkdown remarkPlugins={PLUGINS} components={COMPONENTS}>
        {isWriting ? completeMarkdown(text) : text}
      </ReactMarkdown>
    </div>
  );
});
