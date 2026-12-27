import { invoke } from "@tauri-apps/api/core";
import { onAction, sendNotification } from "@tauri-apps/plugin-notification";

/** Notificação do sistema, fora das janelas da Ness. */
export interface SystemNotification {
  title: string;
  body: string;
}

export function notify({ title, body }: SystemNotification): void {
  // Sem `sound`, o plugin manda a notificação muda no Windows.
  sendNotification({ title, body, sound: "Reminder" });
}

/**
 * Como `notify`, mas ouvida também em tela cheia, quando o Windows segura a
 * notificação e o som dela: a Ness toca o som, e a notificação vai muda.
 */
export async function notifyReminder(
  notification: SystemNotification,
): Promise<void> {
  let played = false;
  try {
    played = await invoke<boolean>("play_fullscreen_alert");
  } catch (error) {
    console.error(error); // o lembrete ainda precisa da notificação
  }
  if (played) {
    sendNotification({ title: notification.title, body: notification.body });
  } else {
    notify(notification);
  }
}

/** Clique em uma notificação que ainda está na tela. */
export function onNotificationClick(handler: () => void): () => void {
  const listening = onAction(() => handler());
  listening.catch(console.error);
  return () => {
    listening.then((listener) => listener.unregister()).catch(() => {});
  };
}
