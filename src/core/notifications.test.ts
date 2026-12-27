import { invoke } from "@tauri-apps/api/core";
import { sendNotification } from "@tauri-apps/plugin-notification";
import { beforeEach, expect, it, vi } from "vitest";

import { notifyReminder } from "./notifications";

vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn() }));
vi.mock("@tauri-apps/plugin-notification", () => ({
  onAction: vi.fn(),
  sendNotification: vi.fn(),
}));

const reminder = { title: "bolo", body: "Lembrete (14:00)" };

beforeEach(() => void vi.mocked(sendNotification).mockReset());

it("leaves the sound to the notification outside fullscreen", async () => {
  vi.mocked(invoke).mockResolvedValue(false);
  await notifyReminder(reminder);
  expect(sendNotification).toHaveBeenCalledExactlyOnceWith({
    ...reminder,
    sound: "Reminder",
  });
});

it("does not repeat the sound already played in fullscreen", async () => {
  vi.mocked(invoke).mockResolvedValue(true);
  await notifyReminder(reminder);
  expect(sendNotification).toHaveBeenCalledExactlyOnceWith(reminder);
});

it("still notifies, with sound, if the check fails", async () => {
  vi.spyOn(console, "error").mockImplementation(() => {});
  vi.mocked(invoke).mockRejectedValue("not found");
  await notifyReminder(reminder);
  expect(sendNotification).toHaveBeenCalledExactlyOnceWith({
    ...reminder,
    sound: "Reminder",
  });
});
