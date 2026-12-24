import { beforeAll, describe, expect, it } from "vitest";

import { describeConfirmation, describeRunningAction } from "./actions";
import i18n from "./i18n";

beforeAll(() => i18n.changeLanguage("pt-BR"));

const describeAction = (name: string, parameters: Record<string, unknown>) =>
  describeConfirmation({ id: "1", name, parameters }, i18n.t);

describe("describeConfirmation", () => {
  it("shows the whole address of a website", () => {
    const url = `https://ness.app/${"a".repeat(500)}?b=1&c=<2>`;
    expect(describeAction("open_website", { url })).toEqual({
      title: "Abrir site?",
      text: url,
    });
  });

  it("shows every parameter of an action without translation", () => {
    expect(describeAction("mail.send", { to: "ana", copies: ["bia"] })).toEqual({
      title: "mail.send?",
      text: 'to: ana\ncopies: ["bia"]',
    });
    expect(describeAction("lock", {}).text).toBe("");
  });

  it("reveals characters that could disguise the text", () => {
    expect(describeAction("a", { x: "a\u202Eb", y: "1\nz: 2" }).text).toBe(
      "x: a\\u{202e}b\ny: 1\\u{a}z: 2",
    );
  });
});

describe("describeRunningAction", () => {
  it("shows the percentage only when the action can measure it", () => {
    const action = { name: "download_file", parameters: { url: "x" } };
    const title = (progress: number | null) =>
      describeRunningAction({ ...action, progress }, i18n.t).title;
    expect(title(null)).toBe("Baixar arquivo…");
    expect(title(0.999)).toBe("Baixar arquivo · 99%");
    expect(title(1)).toBe("Baixar arquivo · 100%");
  });
});
