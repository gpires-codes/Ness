import { useState } from "react";
import { Play } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  ALARM_SOUNDS,
  isSoundFile,
  NO_SOUND,
  pickSoundFile,
  previewSound,
  soundFileName,
  type Tone,
  WINDOWS_SOUND,
} from "@/core/sounds";

/** Itens da lista que não são sons: o arquivo escolhido e a janela de arquivos. */
const FILE = "file";
const CHOOSE_FILE = "choose-file";

/** Escolher um som já o toca; o botão toca de novo. */
export function SoundControl({
  id,
  value,
  tone,
  onChange,
}: {
  id: string;
  value: string;
  tone: Tone;
  onChange: (sound: string) => void;
}) {
  const { t } = useTranslation();
  const [failed, setFailed] = useState(false);
  // Continua na lista depois de trocar de som: dá para voltar a ele, e a lista
  // voltaria ao valor inicial se o item escolhido sumisse.
  const [lastFile, setLastFile] = useState<string | null>(null);
  const file = isSoundFile(value) ? value : lastFile;

  const items = [
    { value: WINDOWS_SOUND, label: t("settings.sound.windows") },
    ...ALARM_SOUNDS.map((sound, index) => ({
      value: sound,
      label: t("settings.sound.alarm", { number: index + 1 }),
    })),
    { value: NO_SOUND, label: t("settings.sound.none") },
    ...(file ? [{ value: FILE, label: soundFileName(file) }] : []),
    { value: CHOOSE_FILE, label: t("settings.sound.chooseFile") },
  ];

  async function preview(sound: string): Promise<boolean> {
    setFailed(false);
    const played = await previewSound(sound, tone);
    setFailed(!played);
    return played;
  }

  async function select(item: string) {
    setFailed(false);
    if (item === CHOOSE_FILE) {
      const chosen = await pickSoundFile(t("settings.sound.files"));
      // Um arquivo que não toca não substitui o som atual.
      if (chosen && (await preview(chosen))) onChange(chosen);
      return;
    }
    const sound = item === FILE && file ? file : item;
    setLastFile(file);
    onChange(sound);
    await preview(sound);
  }

  return (
    <div className="flex w-full flex-col gap-1">
      <div className="flex gap-1">
        <Select
          items={items}
          value={isSoundFile(value) ? FILE : value}
          onValueChange={(item) => {
            if (item) select(String(item)).catch(console.error);
          }}
        >
          <SelectTrigger id={id} className="min-w-0 flex-1">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {items.map((item) => (
              <SelectItem key={item.value} value={item.value}>
                {item.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Button
          type="button"
          variant="outline"
          size="icon"
          aria-label={t("settings.sound.play")}
          title={t("settings.sound.play")}
          disabled={value === NO_SOUND}
          onClick={() => void preview(value)}
        >
          <Play />
        </Button>
      </div>
      {failed && (
        <p className="text-sm text-destructive" role="alert">
          {t("settings.sound.error")}
        </p>
      )}
    </div>
  );
}
