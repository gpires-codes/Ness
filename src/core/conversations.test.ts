import type { UIMessage } from "@tanstack/ai-client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiFetch } from "./api";
import {
  createConversationSaver as createSaver,
  deleteConversation,
  listConversations,
  readConversation,
  wasInterrupted,
} from "./conversations";

vi.mock("./api", () => ({ apiFetch: vi.fn(), apiFetchUrl: vi.fn() }));

const mockedApiFetch = vi.mocked(apiFetch);
const ID = "0198c0de-0000-7000-8000-00000000abcd";
const OTHER = "0198c0de-0000-7000-8000-00000000dcba";

const said = (text: string, role: UIMessage["role"] = "user"): UIMessage => ({
  id: text,
  role,
  parts: [{ type: "text", content: text }],
});
const ok = () => Response.json({ id: ID, title: "Oi" });
const failure = (status: number, detail = "sem espaço") =>
  new Response(JSON.stringify({ detail }), { status });

/** O que cada gravação enviou: a conversa e o texto da última mensagem. */
const saves = () =>
  mockedApiFetch.mock.calls.map(([path, init]) => {
    const last = JSON.parse(String(init?.body)).messages.at(-1);
    return [path, last.id, wasInterrupted(last)];
  });
/** Só o `save`, para os testes que não olham o resto. */
const createConversationSaver = (
  onError: (error: unknown) => void,
  onSaved = vi.fn(),
) => createSaver({ onSaved, onError }).save;
const wait = (time: number) => vi.advanceTimersByTimeAsync(time);

beforeEach(() => {
  vi.useFakeTimers();
  mockedApiFetch.mockReset();
  mockedApiFetch.mockImplementation(async () => ok());
});
afterEach(() => vi.useRealTimers());

describe("reading", () => {
  it("lists the conversations in the order of the API", async () => {
    mockedApiFetch.mockResolvedValue(
      Response.json([
        { id: OTHER, title: "chá", created_at: "x", updated_at: "x" },
        { id: ID, title: "", created_at: "x", updated_at: "x" },
      ]),
    );

    expect(await listConversations()).toEqual([
      { id: OTHER, title: "chá" },
      { id: ID, title: "" },
    ]);
  });

  it("brings the messages back without losing what it does not know", async () => {
    const saved = {
      ...said("Oi"),
      createdAt: "2026-01-30T12:00:00.000Z",
      novo: { a: [1, null] },
    };
    mockedApiFetch.mockResolvedValue(
      Response.json({ id: ID, messages: [saved] }),
    );

    const [message] = await readConversation(ID);

    expect(message.createdAt).toEqual(new Date(saved.createdAt));
    expect(JSON.parse(JSON.stringify(message))).toEqual(saved);
  });

  it("fails with the reason of the API", async () => {
    mockedApiFetch.mockResolvedValue(failure(500, "arquivo danificado"));

    await expect(readConversation(ID)).rejects.toThrow("arquivo danificado");
  });

  it("refuses messages the screen could not show", async () => {
    mockedApiFetch.mockResolvedValue(
      Response.json({ messages: [{ id: "1", role: "user" }] }),
    );

    await expect(readConversation(ID)).rejects.toThrow();
  });
});

describe("deleteConversation", () => {
  it("accepts one that is already gone, but not a failure", async () => {
    mockedApiFetch.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await deleteConversation(ID);
    mockedApiFetch.mockResolvedValueOnce(failure(404));
    await deleteConversation(ID);
    mockedApiFetch.mockResolvedValueOnce(failure(503, "em uso"));
    await expect(deleteConversation(ID)).rejects.toThrow("em uso");
  });
});

describe("createConversationSaver", () => {
  it("groups the pieces of a reply and saves at once when it ends", async () => {
    const save = createConversationSaver(vi.fn());
    for (const text of ["a", "ab", "abc"]) save(ID, [said(text)], true);
    await wait(999);
    expect(saves()).toEqual([]);

    await wait(1);
    expect(saves()).toEqual([[`conversations/${ID}`, "abc", true]]);

    save(ID, [said("abcd")], true);
    save(ID, [said("abcde")], false);
    await wait(0);
    expect(saves().slice(1)).toEqual([[`conversations/${ID}`, "abcde", false]]);

    await wait(60_000);
    expect(saves()).toHaveLength(2);
  });

  it("does not change the messages of the screen", () => {
    const messages = [said("Oi"), said("Olá", "assistant")];
    createConversationSaver(vi.fn())(ID, messages, true);

    expect(messages.some(wasInterrupted)).toBe(false);
  });

  it("saves one at a time, ending with the newest", async () => {
    let finish!: (response: Response) => void;
    mockedApiFetch.mockImplementationOnce(
      () => new Promise((resolve) => (finish = resolve)),
    );
    const save = createConversationSaver(vi.fn());
    save(ID, [said("a")], false);
    save(ID, [said("ab")], false);
    save(ID, [said("abc")], false);
    await wait(10_000);
    expect(saves()).toHaveLength(1);

    finish(ok());
    await wait(0);
    expect(saves().map(([, last]) => last)).toEqual(["a", "abc"]);
  });

  it("saves the previous conversation even after changing to another", async () => {
    let finish!: (response: Response) => void;
    mockedApiFetch.mockImplementationOnce(
      () => new Promise((resolve) => (finish = resolve)),
    );
    const save = createConversationSaver(vi.fn());
    save(ID, [said("a")], false);
    save(ID, [said("ab")], false);
    save(OTHER, [said("b")], false);
    finish(ok());
    await wait(0);

    expect(saves().map(([path, last]) => [path, last])).toEqual([
      [`conversations/${ID}`, "a"],
      [`conversations/${ID}`, "ab"],
      [`conversations/${OTHER}`, "b"],
    ]);
  });

  it("never sends an old version that waited behind another conversation", async () => {
    const finish: (() => void)[] = [];
    mockedApiFetch.mockImplementation(
      () => new Promise((resolve) => finish.push(() => resolve(ok()))),
    );
    const save = createConversationSaver(vi.fn());
    save(ID, [said("a")], false);
    save(ID, [said("ab")], false);
    save(OTHER, [said("b")], false);
    finish[0]();
    await wait(0);
    // Agora "ab" está sendo salva, e "b" espera.
    save(OTHER, [said("bc")], false);
    finish[1]();
    await wait(0);
    finish[2]();
    await wait(60_000);

    expect(saves().map(([, last]) => last)).toEqual(["a", "ab", "bc"]);
  });

  it("reports a failure and tries again until it works", async () => {
    const onError = vi.fn();
    const onSaved = vi.fn();
    mockedApiFetch.mockImplementationOnce(async () => failure(503));
    mockedApiFetch.mockRejectedValueOnce(new Error("offline"));
    createConversationSaver(onError, onSaved)(ID, [said("a")], false);
    await wait(0);
    expect(onError.mock.lastCall?.[0].reason).toBe("sem espaço");

    await wait(5_000);
    expect(onError.mock.lastCall?.[0].message).toBe("offline");
    expect(onSaved).not.toHaveBeenCalled();

    await wait(5_000);
    expect(onSaved.mock.calls).toEqual([[{ id: ID, title: "Oi" }]]);
    await wait(60_000);
    expect(saves()).toHaveLength(3);
  });

  it("knows what has not reached the file yet", async () => {
    mockedApiFetch.mockImplementationOnce(async () => failure(503));
    const saver = createSaver({ onSaved: vi.fn(), onError: vi.fn() });
    saver.save(ID, [said("a")], false);
    expect(saver.unsaved(ID)).toEqual([said("a")]);

    await wait(0);
    expect(saver.unsaved(ID)).toEqual([said("a")]);
    expect(saver.unsaved(OTHER)).toBeUndefined();

    await wait(5_000);
    expect(saver.unsaved(ID)).toBeUndefined();
  });

  it("stops at once when the conversation is removed", async () => {
    let finish!: (response: Response) => void;
    mockedApiFetch.mockImplementationOnce(
      () => new Promise((resolve) => (finish = resolve)),
    );
    const onSaved = vi.fn();
    const onError = vi.fn();
    const saver = createSaver({ onSaved, onError });
    saver.save(ID, [said("a")], false);
    saver.save(ID, [said("ab")], false);
    saver.forget(ID);
    finish(ok());
    await wait(60_000);

    expect(saves()).toHaveLength(1);
    expect(onSaved).not.toHaveBeenCalled();
    expect(onError).not.toHaveBeenCalled();
  });

  it("does not complain about a conversation removed during the save", async () => {
    const onError = vi.fn();
    mockedApiFetch.mockImplementation(async () => failure(404));
    createConversationSaver(onError)(ID, [said("a")], false);
    await wait(60_000);

    expect(saves()).toHaveLength(1);
    expect(onError).not.toHaveBeenCalled();
  });

  it("keeps the newest version when an older one fails", async () => {
    let finish!: (response: Response) => void;
    mockedApiFetch.mockImplementationOnce(
      () => new Promise((resolve) => (finish = resolve)),
    );
    const save = createConversationSaver(vi.fn());
    save(ID, [said("a")], false);
    save(ID, [said("ab")], false);
    finish(failure(503));
    await wait(5_000);

    expect(saves().map(([, last]) => last)).toEqual(["a", "ab"]);
  });

  it("does not insist on a conversation the API refused", async () => {
    const onResult = vi.fn();
    mockedApiFetch.mockImplementation(async () => failure(413, "grande demais"));
    createConversationSaver(onResult)(ID, [said("a")], false);
    await wait(60_000);

    expect(saves()).toHaveLength(1);
    expect(onResult.mock.lastCall?.[0].message).toBe("grande demais");
  });
});
