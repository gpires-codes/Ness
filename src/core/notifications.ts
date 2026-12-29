import { onAction, sendNotification } from "@tauri-apps/plugin-notification";

import type { Tone } from "./sounds";

/** Notificação do sistema, fora das janelas da Ness. */
export interface SystemNotification {
  title: string;
  body: string;
}

/** Nomes que o Windows dá aos sons das notificações. */
const NOTIFICATION_SOUNDS: Record<Tone, string> = {
  reminder: "Reminder",
  notification: "Default",
};

/** `tone` só quando a notificação é que precisa ser ouvida, e não a Ness. */
export function notify(
  { title, body }: SystemNotification,
  tone?: Tone,
): void {
  // Sem `sound`, o plugin manda a notificação muda no Windows.
  sendNotification(
    tone ? { title, body, sound: NOTIFICATION_SOUNDS[tone] } : { title, body },
  );
}

/** Clique em uma notificação que ainda está na tela. */
export function onNotificationClick(handler: () => void): () => void {
  const listening = onAction(() => handler());
  listening.catch(console.error);
  return () => {
    listening.then((listener) => listener.unregister()).catch(() => {});
  };
}
