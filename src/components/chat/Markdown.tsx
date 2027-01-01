import type { Element, ElementContent } from "hast";
import { memo } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkBreaks from "remark-breaks";

import {
  CodeBlock,
  CodeBlockActions,
  CodeBlockContent,
  CodeBlockCopyButton,
  CodeBlockHeader,
  CodeBlockLine,
  CodeBlockTitle,
} from "@/components/ui/code-block";
import { hiddenHost, isWebAddress, openLink } from "@/core/links";
import { completeMarkdown, markdownPlugins } from "@/core/markdown";
import { useHighlightedCode } from "@/hooks/use-highlighted-code";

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

/** Código com as cores da linguagem, se ela for conhecida. */
function MarkdownCode({ node }: { node: Element | undefined }) {
  const code = textOf(node).replace(/\n$/, "");
  const inner = node?.children[0];
  const classes = inner?.type === "element" && inner.properties.className;
  const language =
    (Array.isArray(classes) ? classes : [])
      .map((name) => /^language-(.+)/.exec(String(name))?.[1])
      .find(Boolean) ?? "";
  const lines = useHighlightedCode(code, language);
  const actions = (
    <CodeBlockActions>
      <CodeBlockCopyButton value={code} />
    </CodeBlockActions>
  );
  return (
    <CodeBlock>
      {language ? (
        <CodeBlockHeader>
          <CodeBlockTitle>{language}</CodeBlockTitle>
          {actions}
        </CodeBlockHeader>
      ) : (
        actions
      )}
      <CodeBlockContent>
        {lines.map((line, index) => (
          <CodeBlockLine key={index}>{line}</CodeBlockLine>
        ))}
      </CodeBlockContent>
    </CodeBlock>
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
  pre: ({ node }) => <MarkdownCode node={node} />,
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
