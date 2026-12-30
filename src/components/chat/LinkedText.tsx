import { hiddenHost, openLink, splitLinks } from "@/core/links";

/** Texto da Ness, com os endereços clicáveis. */
export function LinkedText({ text }: { text: string }) {
  return splitLinks(text).map((part, index) => {
    if (typeof part === "string") return part;
    const host = hiddenHost(part);
    const open = () => void openLink(part.url).catch(console.error);
    return (
      <span key={index}>
        {/* Sem `href`: o botão do meio do mouse abriria outra janela do app. */}
        <a
          role="link"
          tabIndex={0}
          title={part.url}
          className="cursor-pointer text-emerald-600 underline underline-offset-2 hover:opacity-80 dark:text-emerald-400"
          onClick={open}
          onKeyDown={(event) => {
            if (event.key === "Enter") open();
          }}
        >
          {part.label}
        </a>
        {host && <span className="text-muted-foreground"> ({host})</span>}
      </span>
    );
  });
}
