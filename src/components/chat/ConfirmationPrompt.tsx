import type { MouseEvent } from "react";
import { ShieldQuestionMark } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { describeConfirmation, type Confirmation } from "@/core/confirmation";

/** Pedido de permissão na janela do app; a ilha pode estar desligada. */
export function ConfirmationPrompt({
  confirmation,
  onAnswer,
}: {
  confirmation: Confirmation;
  onAnswer: (approved: boolean) => void;
}) {
  const { t } = useTranslation();
  const { title, text } = describeConfirmation(confirmation, t);

  /** O 2º clique de um clique duplo cairia no pedido seguinte, ainda não lido. */
  const answer = (approved: boolean) => (event: MouseEvent) => {
    if (event.detail <= 1) onAnswer(approved);
  };

  return (
    <section role="alert" className="glass mb-3 rounded-lg p-3 text-sm">
      <h2 className="flex items-center gap-2 font-medium">
        <ShieldQuestionMark className="size-4 shrink-0 text-amber-500" />
        {title}
      </h2>
      {text && (
        <p className="app-scrollbar mt-2 max-h-32 overflow-y-auto break-words whitespace-pre-wrap text-muted-foreground">
          {text}
        </p>
      )}
      <div className="mt-3 flex justify-end gap-2">
        <Button size="sm" onClick={answer(true)}>
          {t("confirmation.allow")}
        </Button>
        <Button size="sm" variant="outline" onClick={answer(false)}>
          {t("confirmation.deny")}
        </Button>
      </div>
    </section>
  );
}
