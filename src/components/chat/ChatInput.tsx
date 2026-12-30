import { cn } from "cn";
import { ArrowUp, Square } from "lucide-react";
import { useRef } from "react";
import TextareaAutosize from "react-textarea-autosize";

import { useTr } from "@/core/i18n";

import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
} from "@/components/ui/input-group";

interface ChatInputProps {
  className?: string;
  draft: string;
  setDraft: (draft: string) => void;
  onSend: (text: string) => void;
  /** Durante uma resposta: o botão de enviar vira o de parar. */
  onStop?: () => void;
  disabled?: boolean;
}

export function ChatInput({
  className,
  draft,
  setDraft,
  onSend,
  onStop,
  disabled = false,
}: ChatInputProps) {
  const tr = useTr();
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const handleSend = () => {
    if (disabled || !draft.trim()) return;
    onSend(draft);
  };

  return (
    <div className={cn(className, "flex flex-col gap-2 w-full")}>
      <InputGroup
        // Com o campo desligado, o botão de parar não pode parecer desligado.
        className={cn("pt-2", onStop && "has-disabled:opacity-100")}
        onClick={(e) => {
          if (!(e.target as HTMLElement).closest("button"))
            textareaRef.current?.focus();
        }}
      >
        <TextareaAutosize
          className={
            "app-scrollbar flex field-sizing-content min-h-12 max-h-[35vh] w-full resize-none rounded-md px-3 text-base outline-none disabled:opacity-50 md:text-sm"
          }
          ref={textareaRef}
          value={draft}
          placeholder={tr("chat.placeholder")}
          disabled={disabled}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              handleSend();
            }
          }}
        />

        <InputGroupAddon align="block-end">
          {onStop ? (
            <InputGroupButton
              // Outra chave: um clique duplo em enviar não para a resposta.
              key="stop"
              className="ml-auto"
              size="icon-sm"
              variant="default"
              title={tr("chat.stop")}
              onClick={(event) => {
                if (event.detail <= 1) onStop();
              }}
            >
              <Square className="size-3 fill-current" />
              <span className="sr-only">{tr("chat.stop")}</span>
            </InputGroupButton>
          ) : (
            <InputGroupButton
              key="send"
              className="ml-auto aria-disabled:opacity-50"
              size="icon-sm"
              variant="default"
              disabled={disabled}
              aria-disabled={!draft.trim()}
              onClick={handleSend}
            >
              <ArrowUp strokeWidth={2.5} />
            </InputGroupButton>
          )}
        </InputGroupAddon>
      </InputGroup>
    </div>
  );
}
