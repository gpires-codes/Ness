import { beforeEach, describe, expect, it, vi } from "vitest";

import i18n from "./i18n";
import {
  createNoticeCenter,
  decideAlert,
  NESS_SOURCE,
  type Focus,
  type Notice,
  type NoticeSettings,
} from "./notices";
import { NO_SOUND, WINDOWS_SOUND } from "./sounds";

const AWAY: Focus = { windowFocused: false, chatPage: true, islandOpen: false };
const IN_CHAT: Focus = { ...AWAY, windowFocused: true };
const IN_SETTINGS: Focus = { ...IN_CHAT, chatPage: false };
const IN_ISLAND: Focus = { ...AWAY, islandOpen: true };

describe("decideAlert", () => {
  const settings = { sound: "Alarm01", notification: true };
  const everything = { sound: "Alarm01", notification: true };
  const nothing = { sound: null, notification: false };

  it("alerts about a permission only when it is not in view", () => {
    const decide = (focus: Focus) =>
      decideAlert("permission", focus, settings, null);
    expect(decide(IN_CHAT)).toEqual(nothing);
    expect(decide(IN_ISLAND)).toEqual(nothing);
    expect(decide({ ...IN_ISLAND, chatPage: false })).toEqual(nothing);
    expect(decide(AWAY)).toEqual(everything);
    expect(decide(IN_SETTINGS)).toEqual(everything);
  });

  it("always alerts about a reminder", () => {
    for (const focus of [IN_CHAT, IN_ISLAND, AWAY, IN_SETTINGS]) {
      expect(decideAlert("reminder", focus, settings, null)).toEqual(
        everything,
      );
    }
  });

  it("does not cut the sound of a reminder, except for another one", () => {
    expect(decideAlert("permission", AWAY, settings, "reminder")).toEqual({
      sound: null,
      notification: true,
    });
    for (const playing of ["reminder", "permission"] as const) {
      expect(decideAlert("reminder", AWAY, settings, playing)).toEqual(
        everything,
      );
    }
  });

  it("respects the settings", () => {
    const silent = { sound: NO_SOUND, notification: true };
    expect(decideAlert("reminder", AWAY, silent, null)).toEqual({
      sound: null,
      notification: true,
    });
    const soundOnly = { sound: "Alarm01", notification: false };
    expect(decideAlert("reminder", AWAY, soundOnly, null)).toEqual(soundOnly);
  });
});

describe("notice center", () => {
  const reminder = (id: string): Notice => ({
    id,
    source: NESS_SOURCE,
    kind: "reminder",
    title: id,
    text: "Lembrete (13:59)",
  });
  const permission = (id: string): Notice => ({
    id,
    source: NESS_SOURCE,
    kind: "permission",
    title: id,
    text: "https://example.com",
  });
  const settings = {
    reminder: { sound: "Alarm01", notification: true },
    permission: { sound: WINDOWS_SOUND, notification: true },
    download: { sound: "Alarm02", notification: true },
    reply: { sound: NO_SOUND, notification: false },
  };
  const moment = (kind: "download" | "reply"): Notice => ({
    ...permission(kind),
    source: NESS_SOURCE,
    kind,
  });
  /** Espera as tarefas da central. */
  const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

  beforeEach(async () => {
    await i18n.changeLanguage("pt-BR");
  });

  /** O que a pessoa ouviria e veria, em ordem. */
  function setUp(focus = AWAY, changes: Partial<NoticeSettings> = {}) {
    const log: string[] = [];
    const system = {
      focus: vi.fn(async () => focus),
      playSound: vi.fn(async (sound: string, tone: string) => {
        log.push(`play ${sound} ${tone}`);
        return true;
      }),
      stopSound: vi.fn(async () => void log.push("stop")),
      isSoundPlaying: vi.fn(async () => true),
      notify: vi.fn(({ title }: { title: string }, tone?: string) => {
        log.push(`notify ${title}${tone ? ` ${tone}` : ""}`);
      }),
    };
    const center = createNoticeCenter(system);
    const update = async (...notices: Notice[]) => {
      center.update(notices, { ...settings, ...changes }, i18n.t);
      await settle();
    };
    return { log, system, update };
  }

  it("alerts once about each notice", async () => {
    const { log, update } = setUp();
    await update(permission("site"));
    await update(permission("site"));
    expect(log).toEqual(["play windows notification", "notify site"]);
  });

  it("does not alert later about a permission that was in view", async () => {
    const { log, system, update } = setUp(IN_CHAT);
    await update(permission("site"));
    system.focus.mockResolvedValue(AWAY);
    await update(permission("site"));
    expect(log).toEqual([]);
  });

  it("stops the sound when the notice is answered", async () => {
    const { log, update } = setUp();
    await update(permission("site"));
    await update();
    expect(log.at(-1)).toBe("stop");
  });

  it("only stops the sound that the notice started", async () => {
    const { log, update } = setUp();
    await update(reminder("bolo"));
    await update(reminder("bolo"), permission("site"));
    await update(reminder("bolo"));
    expect(log).toEqual([
      "play Alarm01 reminder",
      "notify bolo",
      "notify site",
    ]);
    await update();
    expect(log.at(-1)).toBe("stop");
  });

  it("plays the sound of a permission once the one of a reminder is over", async () => {
    const { log, system, update } = setUp();
    await update(reminder("bolo"));
    system.isSoundPlaying.mockResolvedValue(false);
    await update(reminder("bolo"), permission("site"));
    expect(log.slice(2)).toEqual(["play windows notification", "notify site"]);
  });

  it("puts reminders first when they come with a permission", async () => {
    const { log, update } = setUp();
    await update(permission("site"), reminder("bolo"));
    expect(log).toEqual([
      "play Alarm01 reminder",
      "notify bolo",
      "notify site",
    ]);
  });

  it("joins several reminders in one notification", async () => {
    const { system, update } = setUp();
    await update(reminder("bolo"), reminder("chá"));
    expect(system.playSound).toHaveBeenCalledOnce();
    expect(system.notify).toHaveBeenCalledExactlyOnceWith(
      { title: "2 lembretes venceram", body: "bolo\nchá" },
      undefined,
    );
  });

  it("lets the notification be heard if the sound cannot be played", async () => {
    const { log, system, update } = setUp();
    system.playSound.mockResolvedValue(false);
    await update(reminder("bolo"));
    await update(reminder("bolo"), permission("site"));
    expect(log).toEqual(["notify bolo reminder", "notify site notification"]);
  });

  it("says nothing if the answer comes before the alert", async () => {
    const { log, system, update } = setUp();
    let answerFocus!: (focus: Focus) => void;
    system.focus.mockReturnValue(
      new Promise((resolve) => (answerFocus = resolve)),
    );
    await update(permission("site"));
    await update();
    answerFocus(AWAY);
    await settle();
    expect(log).toEqual([]);
  });

  it("stops a sound that was still starting when the answer came", async () => {
    const { log, system, update } = setUp();
    let start!: (played: boolean) => void;
    system.playSound.mockReturnValue(
      new Promise((resolve) => (start = resolve)),
    );
    await update(permission("site"));
    await update();
    expect(log).toEqual([]);
    start(true);
    await settle();
    expect(log.at(-1)).toBe("stop");
  });

  it("says nothing about a reply unless asked to", async () => {
    const { log, update } = setUp();
    await update(moment("download"), moment("reply"));
    expect(log).toEqual(["play Alarm02 notification", "notify download"]);
  });

  it("alerts once about a download and the reply that follows", async () => {
    for (const reply of [
      { sound: NO_SOUND, notification: true },
      { sound: "Alarm03", notification: false },
    ]) {
      const { log, update } = setUp(AWAY, { reply });
      await update(moment("download"), moment("reply"));
      await update(moment("download"), moment("reply"));
      expect(log).toEqual([
        reply.notification ? "notify reply" : "play Alarm03 notification",
      ]);
    }
  });

  it("keeps alerting after a failure", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const { log, system, update } = setUp();
    system.focus.mockRejectedValueOnce(new Error("closed"));
    await update(permission("site"));
    await update(reminder("bolo"));
    expect(log).toEqual(["play Alarm01 reminder", "notify bolo"]);
  });
});
