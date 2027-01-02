import { beforeAll, describe, expect, it } from "vitest";

import type { ChatTurn } from "@/core/chat";
import type { Download } from "@/core/downloads";
import i18n from "@/core/i18n";
import type { Media } from "@/core/media";

import type { Reminder } from "@/core/reminders";

import { islandCards } from "./cards";

beforeAll(() => i18n.changeLanguage("pt-BR"));

const NOW = new Date(2026, 0, 30, 14, 0).getTime();
const MINUTE = 60_000;

const says = (content: string): Pick<ChatTurn, "content" | "blocks"> => ({
  content,
  blocks: [{ type: "text", text: content }],
});
const question: ChatTurn = { id: "user-1", role: "user", ...says("Olá") };
const answer: ChatTurn = { id: "ness-1", role: "assistant", ...says("Oi") };
const nextQuestion: ChatTurn = { ...question, id: "user-2" };

const cardsOf = (
  conversation: Partial<Parameters<typeof islandCards>[0]>,
  reminders: Partial<Parameters<typeof islandCards>[1]> = {},
  playing: Partial<Parameters<typeof islandCards>[3]> = {},
  downloads: Download[] = [],
) =>
  islandCards(
    {
      messages: [],
      isLoading: false,
      error: undefined,
      confirmation: null,
      runningAction: null,
      ...conversation,
    },
    { due: [], countdowns: [], now: NOW, ...reminders },
    downloads,
    { media: null, isRecent: false, ...playing },
    i18n.t,
  );

const reminder = (
  id: string,
  minutes: number,
  state: Reminder["state"] = "pending",
): Reminder => ({ id, text: `Texto ${id}`, dueAt: NOW + minutes * MINUTE, state });

describe("islandCards", () => {
  it("invites to talk before the first reply, then shows the last one", () => {
    expect(cardsOf({})).toMatchObject([
      { title: "Ness", text: "Envie uma mensagem para começar." },
    ]);

    const [card] = cardsOf({ messages: [question, answer] });
    expect(card).toMatchObject({
      title: "Ness",
      text: "",
      chat: { question: "Olá", reply: [{ type: "text", text: "Oi" }] },
      message: "ready",
    });
    expect(card.summary).toBeUndefined();
  });

  it("shows progress, and not the previous reply, while thinking", () => {
    const messages = [question, answer, nextQuestion];
    expect(cardsOf({ messages, isLoading: true })).toMatchObject([
      {
        title: "Pensando…",
        chat: { question: "Olá", reply: [] },
        progress: "indeterminate",
        message: "busy",
      },
    ]);
  });

  it("thinks again after an action, and keeps what was said", () => {
    const steps = [
      { name: "list_windows", parameters: {}, status: "done" as const },
    ];
    const acted: ChatTurn = {
      ...answer,
      content: "x",
      blocks: [...answer.blocks, { type: "actions", steps }],
    };
    const [card] = cardsOf({ messages: [question, acted], isLoading: true });
    expect(card).toMatchObject({
      title: "Pensando…",
      chat: {
        reply: [
          { type: "text", text: "Oi" },
          { type: "note", text: "Ver janelas abertas: feito." },
        ],
      },
      progress: "indeterminate",
    });
  });

  it("summarizes the reply with its beginning as it arrives", () => {
    const content = `\n${"palavra ".repeat(50)}`;
    const messages = [question, { ...answer, ...says(content) }];
    const [card] = cardsOf({ messages, isLoading: true });

    expect(card.chat?.reply[0].text).toMatch(/^\npalavra/);
    expect(card.summary).toMatch(/^palavra/);
    expect(card.summary).toHaveLength(60);
    expect(card.progress).toBeUndefined();
  });

  it("closes the formatting that is still arriving", () => {
    const messages = [question, { ...answer, ...says("## Fim\n\n- **Ana") }];
    const [card] = cardsOf({ messages, isLoading: true });
    expect(card.chat?.reply[0].text).toBe("## Fim\n\n- **Ana**");
    expect(card.summary).toBe("Fim\n\n• Ana");
  });

  it("shows errors only after the request ends", () => {
    const messages = [question];
    const error = "Configure a chave de API da OpenAI em Configurações.";
    expect(cardsOf({ messages, error })).toMatchObject([
      { icon: "error", title: "Algo deu errado", text: error },
    ]);
    expect(cardsOf({ messages, error, isLoading: true })).toMatchObject([
      { icon: "ness", title: "Pensando…" },
    ]);
  });

  it("puts the permission request, with the real data, before the chat", () => {
    const url = "https://ness.app";
    const confirmation = { id: "c1", name: "open_website", parameters: { url } };
    const [request, chat, ...others] = cardsOf({
      messages: [question, answer],
      isLoading: true,
      confirmation,
    });

    expect(request).toMatchObject({
      id: "confirmation:c1",
      icon: "question",
      urgent: true,
      title: "Abrir site?",
      text: url,
    });
    expect(request.actions.map((action) => action.label)).toEqual([
      "Permitir",
      "Negar",
    ]);
    expect(request.message).toBeUndefined();
    expect(chat).toMatchObject({
      id: "chat",
      title: "Esperando sua permissão",
      chat: { reply: [{ type: "text", text: "Oi" }] },
      message: "busy",
    });
    expect(others).toEqual([]);
  });

  it("does not show the previous reply next to a permission request", () => {
    const confirmation = { id: "c1", name: "lock", parameters: {} };
    const messages = [question, answer, nextQuestion];
    const chat = cardsOf({ messages, isLoading: true, confirmation })[1];
    expect(chat.chat?.reply).toEqual([]);
  });

  it("puts the action in progress, which can be stopped, before the chat", () => {
    const url = "https://ness.app/a.zip";
    const runningAction = {
      name: "download_file",
      parameters: { url },
      progress: 0.425,
    };
    const messages = [question, { ...answer, ...says("Vou baixar") }];
    const cards = cardsOf({ messages, isLoading: true, runningAction });

    expect(cards).toMatchObject([
      {
        icon: "download",
        title: "Baixando o arquivo · 42%",
        summary: "42% · Baixando o arquivo",
        text: url,
        progress: 0.425,
      },
      {
        id: "chat",
        title: "Executando uma ação",
        chat: { reply: [{ type: "text", text: "Vou baixar" }] },
      },
    ]);
    expect(cards[0].actions).toEqual([{ id: "stop", label: "Parar" }]);

    const unmeasured = { ...runningAction, progress: null };
    const [card] = cardsOf({ isLoading: true, runningAction: unmeasured });
    expect(card.progress).toBe("indeterminate");

    const unknown = { ...runningAction, name: "constructor" };
    expect(cardsOf({ isLoading: true, runningAction: unknown })[0].icon).toBe(
      "ness",
    );
  });

  it("describes a countdown, which can be cancelled", () => {
    const [card] = cardsOf({}, { countdowns: [reminder("a", 20)] });
    expect(card).toMatchObject({
      id: "countdown:a",
      icon: "timer",
      title: "Lembrete (14:20)",
      summary: "Texto a",
      text: "Texto a",
      until: NOW + 20 * MINUTE,
      actions: [{ id: "cancel", label: "Cancelar" }],
    });
    expect(card.urgent).toBeUndefined();
  });

  it("describes a due reminder, with the date if it is from another day", () => {
    const due = [reminder("a", -1, "fired"), reminder("b", -24 * 60, "fired")];
    const [today, yesterday] = cardsOf({}, { due });
    expect(today).toMatchObject({
      id: "due:a",
      icon: "alarm",
      urgent: true,
      title: "Lembrete (13:59)",
      actions: [
        { id: "dismiss", label: "Ok" },
        { id: "snooze", label: "Adiar 5 min" },
      ],
    });
    expect(today.until).toBeUndefined();
    expect(yesterday.title).toBe("Lembrete (29/01/2026, 14:00)");
  });

  it("orders everything by importance", () => {
    const reminders = {
      due: [reminder("a", -1, "fired")],
      countdowns: [reminder("b", 1), reminder("c", 2)],
    };
    const ids = (conversation: Parameters<typeof cardsOf>[0]) =>
      cardsOf(conversation, reminders).map((card) => card.id);
    const confirmation = { id: "1", name: "x", parameters: {} };
    const runningAction = { name: "x", parameters: {}, progress: null };

    expect(ids({ isLoading: true, confirmation, runningAction })).toEqual([
      "confirmation:1",
      "due:a",
      "running-action",
      "chat",
      "countdown:b",
      "countdown:c",
    ]);
    const idle = ["due:a", "countdown:b", "countdown:c", "chat"];
    expect(ids({})).toEqual(idle);
    expect(ids({ error: "falhou" })).toEqual([
      "due:a",
      "chat",
      "countdown:b",
      "countdown:c",
    ]);
  });

  it("shows at most three reminders, due ones first", () => {
    const list = (state: Reminder["state"]) =>
      ["1", "2", "3", "4"].map((id) => reminder(id, 1, state));
    const ids = (due: Reminder[]) =>
      cardsOf({}, { due, countdowns: list("pending") }).map(({ id }) => id);

    expect(ids([])).toEqual(["countdown:1", "countdown:2", "countdown:3", "chat"]);
    expect(ids(list("fired").slice(0, 2))).toEqual([
      "due:1",
      "due:2",
      "countdown:1",
      "chat",
    ]);
    expect(ids(list("fired"))).toEqual(["due:1", "due:2", "due:3", "chat"]);
  });

  describe("downloads", () => {
    const download = (id: string, changes: Partial<Download> = {}): Download => ({
      id,
      name: `${id}.zip`,
      state: "running",
      progress: 0.5,
      isPrivate: false,
      ...changes,
    });
    const cardOf = (...downloads: Download[]) =>
      cardsOf({}, {}, {}, downloads)[0];
    const buttons = (...downloads: Download[]) =>
      cardOf(...downloads).actions.map(({ id }) => id);

    it("shows the progress of one, with a button to cancel it", () => {
      expect(cardOf(download("a"))).toMatchObject({
        icon: "download",
        title: "Baixando · 50%",
        text: "a.zip",
        progress: 0.5,
        actions: [{ id: "cancel" }],
      });
      expect(cardOf(download("a", { progress: null }))).toMatchObject({
        title: "Baixando",
        progress: "indeterminate",
      });
    });

    it("puts many together, without a cancel that says not which", () => {
      const other = download("b", { progress: 1 });
      expect(cardOf(download("a"), other)).toMatchObject({
        title: "Baixando 2 arquivos",
        text: "a.zip: Baixando · 50%\nb.zip: Baixando · 100%",
        progress: 0.75,
        actions: [{ id: "open-app" }],
      });
      expect(cardOf(download("a"), download("b", { progress: null }))).toMatchObject(
        { progress: "indeterminate" },
      );
      // Cancelar removeria também o que já terminou.
      expect(buttons(download("a"), download("b", { state: "done" }))).toEqual([
        "open-app",
      ]);
    });

    it("says how they ended, in another card", () => {
      const done = download("a", { state: "done", progress: null });
      const failed = download("b", { state: "failed", progress: null });
      expect(cardOf(done)).toMatchObject({
        icon: "download",
        title: "Download concluído",
        text: "a.zip",
        actions: [{ id: "dismiss" }],
      });
      expect(cardOf(done).progress).toBeUndefined();
      expect(cardOf(done, failed)).toMatchObject({
        icon: "error",
        title: "2 downloads terminaram",
        text: "a.zip: Download concluído\nb.zip: O download falhou",
      });
      expect(cardOf(done).id).not.toBe(cardOf(download("a")).id);
    });

    it("comes before music and a quiet conversation, and leaves room for the dots", () => {
      const reminders = {
        countdowns: ["1", "2", "3"].map((id) => reminder(id, 1)),
      };
      const ids = (conversation: Parameters<typeof cardsOf>[0]) =>
        cardsOf(conversation, reminders, {}, [download("a")]).map(({ id }) => id);
      expect(ids({})).toEqual(["countdown:1", "countdown:2", "downloads", "chat"]);
      expect(ids({ isLoading: true })[0]).toBe("chat");
    });
  });

  describe("media", () => {
    const media: Media = {
      id: "Spotify!App",
      program: "Spotify",
      state: "playing",
      title: "Música",
      artist: "Artista",
      cover: null,
      canSkip: true,
      canGoBack: false,
    };

    it("shows what plays, with its buttons and the message field", () => {
      const [card] = cardsOf({}, {}, { media, isRecent: true });
      expect(card).toMatchObject({
        id: "media",
        title: "Spotify",
        summary: "Música",
        media: { title: "Música", artist: "Artista", isPlaying: true },
        message: "ready",
      });
      expect(card.actions.map(({ id, disabled }) => [id, disabled])).toEqual([
        ["previous", true],
        ["pause", false],
        ["next", false],
      ]);

      const paused = { ...media, state: "paused" as const, title: "" };
      const [other] = cardsOf({}, {}, { media: paused, isRecent: true });
      expect(other.actions[1]).toMatchObject({ id: "play", label: "Continuar" });
      expect(other.media).toMatchObject({ title: "Spotify", isPlaying: false });
    });

    it("comes after what matters more, and gives way when paused", () => {
      const ids = (
        conversation: Parameters<typeof cardsOf>[0],
        isRecent = true,
      ) =>
        cardsOf(
          conversation,
          { countdowns: [reminder("a", 1)] },
          { media, isRecent },
        ).map(({ id }) => id);
      expect(ids({})).toEqual(["countdown:a", "media", "chat"]);
      expect(ids({}, false)).toEqual(["countdown:a", "chat", "media"]);
      expect(ids({ isLoading: true })).toEqual([
        "chat",
        "countdown:a",
        "media",
      ]);
      expect(ids({ error: "x" })[0]).toBe("chat");
    });
  });

  it("has its texts in every language", () => {
    for (const language of ["pt-BR", "en"]) {
      for (const key of [
        "island.error",
        "island.openApp",
        "island.send",
        "island.thinking",
        "island.waiting",
        "island.acting",
        "chat.stop",
        "actions.download_file",
        "confirmation.title",
        "confirmation.allow",
        "confirmation.deny",
        "actions.open_website",
        "actions.create_reminder",
        "actions.list_reminders",
        "actions.cancel_reminder",
        "actions.list_downloads",
        "actions.cancel_download",
        "download.title",
        "download.running",
        "download.manyRunning",
        "download.manyEnded",
        "download.cancel",
        "download.dismiss",
        "download.changeError",
        "chat.status.started",
        "chat.action.started",
        "media.previous",
        "media.play",
        "media.pause",
        "media.next",
        "reminder.title",
        "reminder.many",
        "reminder.ok",
        "reminder.snooze",
        "reminder.cancel",
        "reminder.changeError",
      ]) {
        expect(i18n.exists(key, { lng: language, fallbackLng: [] })).toBe(true);
      }
    }
  });
});
