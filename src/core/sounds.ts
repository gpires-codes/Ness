import { invoke } from "@tauri-apps/api/core";

/**
 * Som de um tipo de aviso, como fica nas configurações: um destes nomes ou o
 * caminho de um arquivo do usuário.
 */
export const WINDOWS_SOUND = "windows";
export const NO_SOUND = "none";
/** Vêm com o Windows, em `C:\Windows\Media`. */
export const ALARM_SOUNDS = Array.from(
  { length: 10 },
  (_, index) => `Alarm${String(index + 1).padStart(2, "0")}`,
);

/**
 * O quanto um aviso insiste. Decide qual é o som padrão do Windows e por
 * quanto tempo um arquivo toca.
 */
export type Tone = "reminder" | "notification";

const SOUND_NAMES = new Set([WINDOWS_SOUND, NO_SOUND, ...ALARM_SOUNDS]);
/** Formatos que o Windows toca sem instalar nada. */
const SOUND_EXTENSIONS = ["mp3", "wav", "m4a", "aac", "flac", "wma"];

export function isSoundFile(sound: string): boolean {
  return !SOUND_NAMES.has(sound);
}

export function soundFileName(path: string): string {
  return path.split(/[\\/]/).at(-1) || path;
}

/** Caminho do arquivo escolhido, ou null se a pessoa desistir. */
export async function pickSoundFile(filterName: string): Promise<string | null> {
  const { open } = await import("@tauri-apps/plugin-dialog");
  return open({
    multiple: false,
    directory: false,
    filters: [{ name: filterName, extensions: SOUND_EXTENSIONS }],
  });
}

/**
 * Toca o som de um aviso no lugar do atual. Devolve false se a notificação é
 * que precisa ser ouvida: a Ness só sabe tocar sons no Windows.
 */
export async function playSound(sound: string, tone: Tone): Promise<boolean> {
  try {
    return await invoke<boolean>("play_sound", { sound, tone });
  } catch (error) {
    console.error(error);
    return false;
  }
}

/** Toca só o começo. Devolve false se o arquivo não puder ser tocado. */
export async function previewSound(
  sound: string,
  tone: Tone,
): Promise<boolean> {
  if (sound === NO_SOUND) {
    await stopSound();
    return true;
  }
  try {
    return await invoke<boolean>("preview_sound", { sound, tone });
  } catch (error) {
    console.error(error);
    return false;
  }
}

export async function stopSound(): Promise<void> {
  await invoke("stop_sound").catch(console.error);
}

/** Se o último som ainda não terminou. */
export async function isSoundPlaying(): Promise<boolean> {
  try {
    return await invoke<boolean>("is_sound_playing");
  } catch (error) {
    console.error(error);
    return false;
  }
}
