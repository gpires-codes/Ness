import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiFetch } from "./api";
import i18n from "./i18n";
import {
  countdowns,
  dueReminders,
  reminderNotice,
  removeReminder,
  snoozeReminder,
  watchReminders,
  type Reminder,
} from "./reminders";

vi.mock("./api", () => ({ apiFetch: vi.fn() }));

const mockedApiFetch = vi.mocked(apiFetch);
let controller: AbortController;

beforeEach(() => {
  vi.useFakeTimers();
  vi.spyOn(console, "error").mockImplementation(() => {});
  mockedApiFetch.mockReset();
  controller = new AbortController();
});
afterEach(() => {
  controller.abort();
  vi.restoreAllMocks();
  vi.useRealTimers();
});

const DUE_AT = "2026-01-30T12:20:00.123456Z";
const event = (text: string) =>
  `data: ${JSON.stringify({
    reminders: [{ id: "1", text, due_at: DUE_AT, state: "pending" }],
  })}\n\n`;

/** Conexão controlada pelo teste. */
function connection() {
  let stream!: ReadableStreamDefaultController<Uint8Array>;
  const body = new ReadableStream<Uint8Array>({
    start: (controller) => void (stream = controller),
  });
  return {
    response: new Response(body),
    send: (data: Uint8Array | string) =>
      stream.enqueue(
        typeof data === "string" ? new TextEncoder().encode(data) : data,
      ),
    close: () => stream.close(),
    fail: () => stream.error(new Error("connection lost")),
  };
}

function watch() {
  const texts: string[][] = [];
  const received: Reminder[][] = [];
  void watchReminders((reminders) => {
    received.push(reminders);
    texts.push(reminders.map(({ text }) => text));
  }, controller.signal);
  return { texts, received };
}
const settle = () => vi.advanceTimersByTimeAsync(0);

describe("watchReminders", () => {
  it("delivers each list, with the due time in milliseconds", async () => {
    const api = connection();
    mockedApiFetch.mockResolvedValue(api.response);
    const { received } = watch();
    api.send(event("bolo"));
    await settle();

    expect(mockedApiFetch).toHaveBeenCalledExactlyOnceWith("reminders/events", {
      signal: controller.signal,
    });
    expect(received).toEqual([
      [{ id: "1", text: "bolo", dueAt: Date.parse(DUE_AT), state: "pending" }],
    ]);
  });

  it("joins events split anywhere and separates the ones that come together", async () => {
    const api = connection();
    mockedApiFetch.mockResolvedValue(api.response);
    const { texts } = watch();
    const bytes = new TextEncoder().encode(event("chá ☕") + event("pão"));
    for (const byte of bytes.slice(0, 120)) api.send(Uint8Array.of(byte));
    api.send(bytes.slice(120));
    await settle();

    expect(texts).toEqual([["chá ☕"], ["pão"]]);
  });

  it("skips an invalid event and keeps listening", async () => {
    const api = connection();
    mockedApiFetch.mockResolvedValue(api.response);
    const { texts } = watch();
    api.send(event("bolo").replace(DUE_AT, "amanhã"));
    api.send(event("chá"));
    await settle();

    expect(texts).toEqual([["chá"]]);
    expect(console.error).toHaveBeenCalledOnce();
  });

  it("reconnects, waiting longer each time until it works again", async () => {
    mockedApiFetch.mockRejectedValue(new Error("offline"));
    const { texts } = watch();
    const calls = () => mockedApiFetch.mock.calls.length;
    await settle();
    expect(calls()).toBe(1);
    await vi.advanceTimersByTimeAsync(999);
    expect(calls()).toBe(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(calls()).toBe(2);
    await vi.advanceTimersByTimeAsync(1_999);
    expect(calls()).toBe(2);
    await vi.advanceTimersByTimeAsync(1);
    expect(calls()).toBe(3);
    // Nunca mais de 30 s.
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    const before = calls();
    const api = connection();
    mockedApiFetch.mockResolvedValue(api.response);
    await vi.advanceTimersByTimeAsync(30_000);
    expect(calls()).toBe(before + 1);

    api.send(event("bolo"));
    await settle();
    expect(texts).toEqual([["bolo"]]);

    // Depois de funcionar, a espera volta ao começo.
    api.fail();
    await vi.advanceTimersByTimeAsync(1_000);
    expect(calls()).toBe(before + 2);
  });

  it("reconnects when the API refuses or closes the connection", async () => {
    const api = connection();
    mockedApiFetch
      .mockResolvedValueOnce(new Response(null, { status: 503 }))
      .mockResolvedValueOnce(api.response)
      .mockReturnValue(new Promise(() => {}));
    watch();
    await vi.advanceTimersByTimeAsync(1_000);
    expect(mockedApiFetch).toHaveBeenCalledTimes(2);
    api.close();
    await vi.advanceTimersByTimeAsync(2_000);
    expect(mockedApiFetch).toHaveBeenCalledTimes(3);
  });

  it("stops while connected and while waiting to reconnect", async () => {
    const api = connection();
    mockedApiFetch.mockResolvedValueOnce(api.response);
    const { texts } = watch();
    await settle();
    controller.abort();
    api.send(event("bolo"));
    await vi.advanceTimersByTimeAsync(60_000);
    expect(texts).toEqual([]);

    controller = new AbortController();
    mockedApiFetch.mockReset().mockRejectedValue(new Error("offline"));
    watch();
    await settle();
    controller.abort();
    await vi.advanceTimersByTimeAsync(60_000);
    expect(mockedApiFetch).toHaveBeenCalledOnce();
  });
});

describe("changing a reminder", () => {
  it("calls the API, and accepts a reminder that is already gone", async () => {
    mockedApiFetch
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValueOnce(new Response(null, { status: 404 }));
    await snoozeReminder("a/b");
    await removeReminder("a/b");

    expect(mockedApiFetch.mock.calls).toEqual([
      ["reminders/a%2Fb/snooze", { method: "POST" }],
      ["reminders/a%2Fb", { method: "DELETE" }],
    ]);
  });

  it("reports that the change was not saved", async () => {
    mockedApiFetch.mockResolvedValue(new Response(null, { status: 503 }));
    await expect(removeReminder("1")).rejects.toThrow("503");
  });
});

describe("lists", () => {
  const HOUR = 60 * 60_000;
  const make = (id: string, dueAt: number, state: Reminder["state"]) => ({
    id,
    text: "",
    dueAt,
    state,
  });
  const all = [
    make("old", -2 * HOUR, "fired"),
    make("recent", -1, "fired"),
    make("later", HOUR + 1, "pending"),
    make("hour", HOUR, "pending"),
    make("soon", 1, "pending"),
  ];
  const ids = (reminders: Reminder[]) => reminders.map(({ id }) => id);

  it("puts the reminder that has just fired first", () => {
    expect(ids(dueReminders(all))).toEqual(["recent", "old"]);
  });

  it("counts down only the last hour, the closest first", () => {
    expect(ids(countdowns(all, 0))).toEqual(["soon", "hour"]);
    expect(ids(countdowns(all, 1))).toEqual(["soon", "hour", "later"]);
  });
});

describe("reminderNotice", () => {
  const NOW = new Date(2026, 0, 30, 14, 0).getTime();
  const fired: Reminder = {
    id: "1",
    text: "bolo",
    dueAt: NOW - 60_000,
    state: "fired",
  };

  it("puts the text first, then when it was due", async () => {
    await i18n.changeLanguage("pt-BR");
    expect(reminderNotice(fired, NOW, i18n.t)).toMatchObject({
      kind: "reminder",
      title: "bolo",
      text: "Lembrete (13:59)",
    });
  });

  it("is another notice after a snooze, but not as time goes by", () => {
    const { id } = reminderNotice(fired, NOW, i18n.t);
    expect(reminderNotice(fired, NOW + 30_000, i18n.t).id).toBe(id);
    const snoozed = { ...fired, dueAt: NOW + 5 * 60_000 };
    expect(reminderNotice(snoozed, NOW, i18n.t).id).not.toBe(id);
  });
});
