import { emitTo, listen } from "@tauri-apps/api/event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  createSettingsPublisher,
  createStatePublisher,
  onIslandRequest,
  onIslandSettings,
  onIslandState,
  requestFromIsland,
  type IslandSettings,
  type IslandState,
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

describe("state sent to the island", () => {
  it("answers with the current state when the island loads later", async () => {
    const publish = createStatePublisher();
    const current: IslandState = { status: "responding", reply: "Oi" };
    onIslandRequest((request) => {
      if (request.type === "state") void publish(current);
    });
    await publish(current);

    const onState = vi.fn();
    onIslandState(onState);
    await settle();

    expect(onState).toHaveBeenCalledExactlyOnceWith(current);
  });

  it("sends one state at a time and skips the outdated ones", async () => {
    const finish: Array<() => void> = [];
    vi.mocked(emitTo).mockImplementation(
      () => new Promise<void>((resolve) => finish.push(resolve)),
    );
    const sent = () => vi.mocked(emitTo).mock.calls.map((call) => call[2]);
    const publish = createStatePublisher();

    void publish({ status: "thinking" });
    void publish({ status: "responding", reply: "O" });
    void publish({ status: "idle", reply: "Oi" });
    expect(sent()).toEqual([{ status: "thinking" }]);

    finish[0]();
    await settle();
    expect(sent()).toEqual([
      { status: "thinking" },
      { status: "idle", reply: "Oi" },
    ]);
  });

  it("keeps sending after a failure", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    vi.mocked(emitTo).mockRejectedValueOnce(new Error("closed"));
    const onState = vi.fn();
    onIslandState(onState);
    await settle();

    const publish = createStatePublisher();
    await publish({ status: "thinking" });
    await publish({ status: "idle", reply: "" });

    expect(onState).toHaveBeenLastCalledWith({ status: "idle", reply: "" });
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
    requestFromIsland({ type: "open" });
    requestFromIsland({ type: "confirm", id: "c1", approved: false });
    await settle();

    expect(onRequest.mock.calls).toEqual([
      [{ type: "send", text: "Olá" }],
      [{ type: "open" }],
      [{ type: "confirm", id: "c1", approved: false }],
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
      { type: "confirm", id: "c1" },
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
    requestFromIsland({ type: "open" });
    await settle();

    expect(onRequest).not.toHaveBeenCalled();
    expect(listeners.get("main/island:request")?.size).toBe(0);
  });
});
