import { getCurrentWindow } from "@tauri-apps/api/window";

/** Na bandeja ou minimizada; atrás de outra janela não conta. */
export async function isCurrentWindowHidden(): Promise<boolean> {
  const window = getCurrentWindow();
  return !(await window.isVisible()) || (await window.isMinimized());
}
