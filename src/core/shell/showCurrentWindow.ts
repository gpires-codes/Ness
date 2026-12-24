import { getCurrentWindow } from "@tauri-apps/api/window";

/** Traz a janela de volta, esteja ela na bandeja, minimizada ou atrás de outra. */
export async function showCurrentWindow(): Promise<void> {
  const window = getCurrentWindow();
  await window.show();
  await window.unminimize();
  await window.setFocus();
}
