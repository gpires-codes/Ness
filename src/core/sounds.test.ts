import { invoke } from "@tauri-apps/api/core";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  ALARM_SOUNDS,
  isSoundFile,
  NO_SOUND,
  playReminderSound,
  previewSound,
  soundFileName,
  WINDOWS_SOUND,
} from "./sounds";

vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn() }));
const mockedInvoke = vi.mocked(invoke);

beforeEach(() => {
  mockedInvoke.mockReset().mockResolvedValue(true);
  vi.spyOn(console, "error").mockImplementation(() => {});
});

it("tells the sounds of Windows from the files of the user", () => {
  expect(ALARM_SOUNDS).toHaveLength(10);
  expect([ALARM_SOUNDS[0], ALARM_SOUNDS[9]]).toEqual(["Alarm01", "Alarm10"]);
  for (const sound of [WINDOWS_SOUND, NO_SOUND, ...ALARM_SOUNDS]) {
    expect(isSoundFile(sound)).toBe(false);
  }
  const file = "C:\\Músicas\\meu som.mp3";
  expect(isSoundFile(file)).toBe(true);
  expect(soundFileName(file)).toBe("meu som.mp3");
});

describe("playing", () => {
  it("plays the chosen sound", async () => {
    expect(await playReminderSound("Alarm03")).toBe(true);
    expect(mockedInvoke).toHaveBeenCalledExactlyOnceWith(
      "play_reminder_sound",
      { sound: "Alarm03" },
    );
  });

  it("respects the choice of no sound", async () => {
    expect(await playReminderSound(NO_SOUND)).toBe(true);
    expect(mockedInvoke).not.toHaveBeenCalled();
  });

  it("leaves the sound to the notification if it fails", async () => {
    mockedInvoke.mockRejectedValue("not found");
    expect(await playReminderSound("Alarm03")).toBe(false);
  });

  it("reports a file that cannot be previewed", async () => {
    mockedInvoke.mockResolvedValue(false);
    expect(await previewSound("C:\\a.mp3")).toBe(false);
  });
});
