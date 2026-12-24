import { emitTo, listen } from "@tauri-apps/api/event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  createCardsPublisher,
  createSettingsPublisher,
  onIslandCards,
  onIslandRequest,
  onIslandSettings,
  requestFromIsland,
  type Card,
  type IslandSettings,
} from "./island";

vi.mock("@tauri-apps/api/event", () => ({ emitTo: vi.fn(), listen: vi.fn() }));

type Listener = (event: { payload: unknown }) => void;

/** Entrega os eventos como o Tauri: por janela e em JSON. */
const listeners = new Map<string, Set<Listener>>();

function deliver(window: string, event: string, payload: unknown) {
  const json = JSON.stringify(payload);
  for (const listener of listeners.get(`${window}/${event}`) ?? []) {
    listener({ payload: JSON.parse(json) });
  }
}

/** Espera as promessas pendentes. */
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

beforeEach(() => {
  listeners.clear();
  vi.restoreAllMocks();
  vi.mocked(emitTo).mockImplementation(async (window, event, payload) =>
    deliver(String(window), event, payload),
  );
  vi.mocked(listen).mockImplementation(async (event, handler, options) => {
    const key = `${String(options?.target)}/${event}`;
    const group = listeners.get(key) ?? new Set<Listener>();
    listeners.set(key, group.add(handler as Listener));
    return () => void group.delete(handler as Listener);
  });
});

const card = (text: string, id = "chat"): Card => ({
  id,
  icon: "ness",
  title: "Ness",
  text,
  actions: [],
});

describe("cards sent to the island", () => {
  it("answers with the current cards when the island loads later", async () => {
    const publish = createCardsPublisher();
    const current = [card("Oi"), card("", "outro")];
    onIslandRequest((request) => {
      if (request.type === "cards") void publish(current);
    });
    await publish(current);

    const onCards = vi.fn();
    onIslandCards(onCards);
    await settle();

    expect(onCards).toHaveBeenCalledExactlyOnceWith(current);
  });

  it("sends one list at a time and skips the outdated ones", async () => {
    const finish: Array<() => void> = [];
    vi.mocked(emitTo).mockImplementation(
      () => new Promise<void>((resolve) => finish.push(resolve)),
    );
    const sent = () => vi.mocked(emitTo).mock.calls.map((call) => call[2]);
    const publish = createCardsPublisher();

    void publish([card("")]);
    void publish([card("O")]);
    void publish([card("Oi")]);
    expect(sent()).toEqual([[card("")]]);

    finish[0]();
    await settle();
    expect(sent()).toEqual([[card("")], [card("Oi")]]);
  });

  it("keeps sending after a failure", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    vi.mocked(emitTo).mockRejectedValueOnce(new Error("closed"));
    const onCards = vi.fn();
    onIslandCards(onCards);
    await settle();

    const publish = createCardsPublisher();
    await publish([card("O")]);
    await publish([card("Oi")]);

    expect(onCards).toHaveBeenLastCalledWith([card("Oi")]);
  });

  it("ignores lists it could not show", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const onCards = vi.fn();
    onIslandCards(onCards);
    await settle();
    const invalid = [
      [],
      [card("a"), card("b")],
      [{ ...card(""), icon: "outro" }],
      [{ ...card(""), progress: 2 }],
    ];
    for (const cards of invalid) deliver("island", "island:cards", cards);

    expect(onCards).not.toHaveBeenCalled();
  });
});

describe("settings sent to the island", () => {
  const current: IslandSettings = {
    enabled: true,
    theme: "glass",
    language: "system",
  };

  it("answers with the current settings when the island loads later", async () => {
    const publish = createSettingsPublisher();
    onIslandRequest((request) => {
      if (request.type === "settings") void publish(current);
    });

    const onSettings = vi.fn();
    onIslandSettings(onSettings);
    await settle();

    expect(onSettings).toHaveBeenCalledExactlyOnceWith(current);
  });

  it("ignores an unknown theme", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const onSettings = vi.fn();
    onIslandSettings(onSettings);
    await settle();
    deliver("island", "island:settings", { ...current, theme: "app" });

    expect(onSettings).not.toHaveBeenCalled();
  });
});

describe("requests from the island", () => {
  it("delivers messages without surrounding spaces", async () => {
    const onRequest = vi.fn();
    onIslandRequest(onRequest);
    requestFromIsland({ type: "send", text: "  Olá  " });
    requestFromIsland({ type: "action", card: "chat", action: "open-app" });
    await settle();

    expect(onRequest.mock.calls).toEqual([
      [{ type: "send", text: "Olá" }],
      [{ type: "action", card: "chat", action: "open-app" }],
    ]);
  });

  it("ignores invalid payloads", async () => {
    const logged = vi.spyOn(console, "error").mockImplementation(() => {});
    const onRequest = vi.fn();
    onIslandRequest(onRequest);
    const invalid = [
      null,
      { type: "quit" },
      { type: "send", text: "  " },
      { type: "action", card: "chat" },
    ];
    for (const payload of invalid) {
      deliver("main", "island:request", payload);
    }

    expect(onRequest).not.toHaveBeenCalled();
    expect(logged).toHaveBeenCalledTimes(invalid.length);
  });

  it("stops listening, even if stopped before the listener is ready", async () => {
    const onRequest = vi.fn();
    onIslandRequest(onRequest)();
    await settle();
    requestFromIsland({ type: "settings" });
    await settle();

    expect(onRequest).not.toHaveBeenCalled();
    expect(listeners.get("main/island:request")?.size).toBe(0);
  });
});
