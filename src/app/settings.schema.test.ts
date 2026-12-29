import { expect, it } from "vitest";

import { migrate, sanitize } from "@/core/settings/engine";

import { settingsSchema } from "./settings.schema";

it("keeps the reminder sound chosen before the other notices existed", () => {
  const saved = { reminderSound: "C:\\Músicas\\bolo.mp3", __v: 2 };
  expect(sanitize(settingsSchema, migrate(settingsSchema, saved))).toMatchObject(
    {
      reminderSound: "C:\\Músicas\\bolo.mp3",
      reminderNotification: true,
      permissionSound: "windows",
      permissionNotification: true,
      downloadSound: "windows",
      downloadNotification: true,
      // A resposta só avisa se a pessoa pedir.
      replySound: "none",
      replyNotification: false,
    },
  );
});
