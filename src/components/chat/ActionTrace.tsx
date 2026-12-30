import { Check, ListChecks } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ActionIcon } from "@/components/ActionIcon";
import {
  Trace,
  TraceCollapsible,
  TraceCollapsibleContent,
  TraceCollapsibleTrigger,
  TraceDescription,
  TraceIcon,
  TraceLine,
  TraceTitle,
} from "@/components/ui/trace";
import {
  actionIcon,
  actionLabel,
  actionSubject,
  describeParameters,
} from "@/core/actions";
import type { ActionStep } from "@/core/chat";

const LINE_STATUS = {
  running: "running",
  failed: "error",
  done: undefined,
  denied: undefined,
  unavailable: undefined,
} as const;

/** Uma ação: o que foi feito, em quê e como acabou. Aberta, tudo o que ela recebeu. */
function ActionLine({ step }: { step: ActionStep }) {
  const { t } = useTranslation();
  const { name, parameters, status, progress } = step;
  const isRunning = status === "running";
  const subject = actionSubject(name, parameters, t);
  const details = describeParameters(parameters, t);
  const statusLabel = t(`chat.status.${status}`);

  const line = (
    <TraceLine status={LINE_STATUS[status]}>
      <TraceIcon>
        <ActionIcon name={actionIcon(name)} isRunning={isRunning} />
      </TraceIcon>
      <TraceTitle className="shrink-0 font-medium">
        {actionLabel(name, parameters, t)}
      </TraceTitle>
      {subject && (
        <TraceDescription className="min-w-0 shrink truncate text-muted-foreground">
          {subject}
        </TraceDescription>
      )}
      {status === "done" ? (
        <TraceIcon className="text-emerald-600 dark:text-emerald-400">
          <Check className="size-3.5" />
        </TraceIcon>
      ) : (
        !isRunning && (
          <TraceDescription className="text-inherit">
            · {statusLabel}
          </TraceDescription>
        )
      )}
      {isRunning && typeof progress === "number" && (
        <TraceDescription>{Math.floor(progress * 100)}%</TraceDescription>
      )}
      {(isRunning || status === "done") && (
        <span className="sr-only">{statusLabel}</span>
      )}
    </TraceLine>
  );
  if (!details) return line;

  return (
    <TraceCollapsible>
      <TraceCollapsibleTrigger>{line}</TraceCollapsibleTrigger>
      <TraceCollapsibleContent className="text-sm whitespace-pre-wrap">
        {details}
      </TraceCollapsibleContent>
    </TraceCollapsible>
  );
}

/**
 * Ações feitas uma logo após a outra. Mais de uma vira um grupo, aberto durante
 * a resposta e recolhido no fim, a não ser que a pessoa escolha.
 */
export function ActionTrace({
  steps,
  isResponding,
}: {
  steps: ActionStep[];
  isResponding: boolean;
}) {
  const { t } = useTranslation();
  const [choice, setChoice] = useState<boolean | null>(null);
  // Cada posição é sempre da mesma ação, em andamento e depois terminada.
  const lines = steps.map((step, index) => (
    <ActionLine key={index} step={step} />
  ));
  if (steps.length === 1) return <Trace>{lines}</Trace>;

  const total = (...statuses: ActionStep["status"][]) =>
    steps.filter(({ status }) => statuses.includes(status)).length;
  const failed = total("failed", "unavailable");
  const denied = total("denied");
  // Recolhido, o grupo não pode esconder que algo deu errado.
  const problems = [
    failed > 0 && t("chat.stepsFailed", { total: failed }),
    denied > 0 && t("chat.stepsDenied", { total: denied }),
  ].filter(Boolean);

  return (
    <Trace>
      <TraceCollapsible open={choice ?? isResponding} onOpenChange={setChoice}>
        <TraceCollapsibleTrigger>
          <TraceLine>
            <TraceIcon>
              <ListChecks />
            </TraceIcon>
            <TraceTitle>{t("chat.steps", { total: steps.length })}</TraceTitle>
            {problems.length > 0 && (
              <TraceDescription>· {problems.join(" · ")}</TraceDescription>
            )}
          </TraceLine>
        </TraceCollapsibleTrigger>
        <TraceCollapsibleContent>
          <Trace>{lines}</Trace>
        </TraceCollapsibleContent>
      </TraceCollapsible>
    </Trace>
  );
}
