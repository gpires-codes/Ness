import { useTranslation } from "react-i18next";

import { ActionIcon } from "@/components/ActionIcon";

/**
 * A Ness está usando outro programa. Fica fora da conversa, que pode estar
 * rolada para cima: a pessoa precisa saber como interromper.
 */
export function ControlNotice() {
  const { t } = useTranslation();
  return (
    <p className="glass mb-3 flex shrink-0 items-center gap-2 rounded-lg px-3 py-2 text-sm">
      <ActionIcon name="control" />
      <span className="font-medium">{t("actions.control_screen")}</span>
      <span className="text-muted-foreground">{t("chat.moveMouse")}</span>
    </p>
  );
}
