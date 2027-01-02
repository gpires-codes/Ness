import { afterEach, beforeAll, expect, it, vi } from "vitest";

import { apiFetch } from "./api";
import {
  downloadNotices,
  downloadStatus,
  removeDownload,
  watchDownloads,
  type Download,
} from "./downloads";
import i18n from "./i18n";

vi.mock("./api", () => ({ apiFetch: vi.fn() }));
const mockedApiFetch = vi.mocked(apiFetch);

beforeAll(async () => {
  await i18n.changeLanguage("pt-BR");
});
afterEach(() => vi.restoreAllMocks());

const download = (changes: Partial<Download> = {}): Download => ({
  id: "1",
  name: "a.zip",
  state: "running",
  progress: null,
  isPrivate: false,
  ...changes,
});

it("receives the list and ignores what is not one", async () => {
  vi.spyOn(console, "error").mockImplementation(() => {});
  const item = { id: "1", name: "a.zip", state: "running", progress: 0.5 };
  const events = [
    { downloads: [{ ...item, is_private: true }] },
    { downloads: [{ ...item, is_private: false, state: "other" }] },
  ];
  mockedApiFetch.mockResolvedValue(
    new Response(
      events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join(""),
    ),
  );
  const controller = new AbortController();
  const received: Download[][] = [];
  void watchDownloads((list) => received.push(list), controller.signal);

  await vi.waitFor(() => expect(console.error).toHaveBeenCalled());
  controller.abort();
  expect(received).toEqual([[download({ progress: 0.5, isPrivate: true })]]);
});

it("does not complain about one that already left the list", async () => {
  mockedApiFetch.mockResolvedValue(new Response(null, { status: 404 }));
  await removeDownload("a/b");
  expect(mockedApiFetch).toHaveBeenLastCalledWith("downloads/a%2Fb", {
    method: "DELETE",
  });
  mockedApiFetch.mockResolvedValue(new Response(null, { status: 500 }));
  await expect(removeDownload("1")).rejects.toThrow("500");
});

it("says how it is going, without rounding up to the end", () => {
  expect(downloadStatus(download(), i18n.t)).toBe("Baixando");
  expect(downloadStatus(download({ progress: 0.999 }), i18n.t)).toBe(
    "Baixando · 99%",
  );
});

it("tells only the ones that ended, and hides an anonymous name", () => {
  const notices = downloadNotices(
    [
      download(),
      download({ id: "2", state: "done" }),
      download({ id: "3", state: "failed", isPrivate: true }),
    ],
    i18n.t,
  );
  expect(notices).toMatchObject([
    {
      id: "download:2",
      kind: "reply",
      title: "Download concluído",
      text: "a.zip",
    },
    { title: "O download falhou", text: "Conversa anônima" },
  ]);
});
