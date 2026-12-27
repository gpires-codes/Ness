import { onAction, sendNotification } from "@tauri-apps/plugin-notification";

/** Notificação do sistema, fora das janelas da Ness. */
export interface SystemNotification {
  title: string;
  body: string;
}

/** `silent` quando a Ness já cuida do som. */
export function notify(
  { title, body }: SystemNotification,
  { silent = false } = {},
): void {
  // Sem `sound`, o plugin manda a notificação muda no Windows.
  sendNotification(silent ? { title, body } : { title, body, sound: "Reminder" });
}

/** Clique em uma notificação que ainda está na tela. */
export function onNotificationClick(handler: () => void): () => void {
  const listening = onAction(() => handler());
  listening.catch(console.error);
  return () => {
    listening.then((listener) => listener.unregister()).catch(() => {});
  };
}
