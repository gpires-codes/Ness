import { beforeAll, describe, expect, it } from "vitest";

import {
  CONTROLLING,
  describeConfirmation,
  describePastAction,
  describeRunningAction,
} from "./actions";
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
    expect(describeAction("mail.send", { to: "ana", copies: ["bia"] })).toEqual(
      {
        title: "mail.send?",
        text: "to: ana\ncopies (1):\n• bia",
      },
    );
    expect(describeAction("lock", {}).text).toBe("");
  });

  it("shows the list of files after everything else", () => {
    expect(
      describeAction("move_files", {
        paths: ["Downloads\\a.pdf", "b\nSubstituir: não"],
        folder: "Documents",
        replace: true,
      }),
    ).toEqual({
      title: "Mover arquivos?",
      text:
        "Pasta: Documents\nSubstituir se já existir: sim\nArquivos (2):\n" +
        "• Downloads\\a.pdf\n• b\\u{a}Substituir: não",
    });
  });

  it("reveals characters that could disguise the text", () => {
    expect(describeAction("a", { x: "a\u202Eb", y: "1\nz: 2" }).text).toBe(
      "x: a\\u{202e}b\ny: 1\\u{a}z: 2",
    );
  });

  it("warns before the address when it may carry what was read", () => {
    const url = "https://mau.com/?d=1";
    const { text } = describeConfirmation(
      { id: "1", name: "open_website", parameters: { url }, mayLeak: true },
      i18n.t,
    );
    expect(text).toMatch(
      /^Confira o endereço: .+\n\nhttps:\/\/mau\.com\/\?d=1$/,
    );
  });
});

describe("the reason to ask", () => {
  it("says when the address is in the user's own network", () => {
    const parameters = { url: "http://192.168.0.1" };
    const { text } = describeConfirmation(
      { id: "1", name: "read_website", parameters, isLocal: true },
      i18n.t,
    );
    expect(text).toMatch(/da sua rede.+\n\nhttp:\/\/192\.168\.0\.1$/);
  });

  it("says when it is the number of files", () => {
    const parameters = { path: "a", new_name: "b" };
    const { text } = describeConfirmation(
      { id: "1", name: "rename_file", parameters, manyFiles: 12 },
      i18n.t,
    );
    expect(text).toBe(
      "São muitos arquivos: 12 nesta resposta.\n\nArquivo: a\nNovo nome: b",
    );
  });
});

describe("an action that does more than one thing", () => {
  it("says which one, to ask and afterwards", () => {
    const parameters = { command: "close", program: "Word" };
    expect(describeAction("change_window", parameters)).toEqual({
      title: "Fechar janela?",
      text: "O que fazer: fechar\nPrograma: Word",
    });
    expect(describePastAction("change_window", parameters, i18n.t)).toBe(
      "Fechar janela (Word)",
    );
    expect(
      describePastAction(
        "change_window",
        { command: "minimize", every: true },
        i18n.t,
      ),
    ).toBe("Minimizar janelas");
    expect(
      describePastAction("control_music", { command: "next" }, i18n.t),
    ).toBe("Próxima música");
  });

  it("falls back to the general name", () => {
    expect(describeAction("change_window", { command: "explode" })).toEqual({
      title: "Mudar janela?",
      text: "explode",
    });
  });
});

describe("using another program", () => {
  const click = {
    id: "1",
    name: "click_item",
    parameters: { item: 12, name: "Enviar" },
    program: "chrome",
  };

  it("asks once for the whole conversation", () => {
    const request = { ...click, wholeConversation: true };
    expect(describeConfirmation(request, i18n.t)).toEqual(
      {
        title: "Usar chrome?",
        text: expect.stringMatching(
          /em chrome até o fim desta conversa.+\n\nPrimeiro passo:\n\nEnviar$/,
        ) as string,
      },
    );
  });

  it("warns about a step that may not have a way back", () => {
    const { title, text } = describeConfirmation(
      { ...click, highRisk: true },
      i18n.t,
    );
    expect(title).toBe("Clicar?");
    expect(text).toMatch(/^Este passo, em chrome, pode enviar.+\n\nEnviar$/);
  });

  it("says that Ness is in control, and how to stop it", () => {
    const step = { ...click, progress: null };
    expect(describeRunningAction(step, i18n.t)).toEqual({
      title: "A Ness está no controle",
      summary: "A Ness está no controle",
      text: "Clicar (Enviar)\nMexa no mouse para interromper.",
    });
    expect(describeRunningAction(CONTROLLING, i18n.t).text).toBe(
      "Mexa no mouse para interromper.",
    );
  });
});

describe("a file that can run a program", () => {
  it("warns only when the risk is high", () => {
    const confirmation = {
      id: "1",
      name: "open_file",
      parameters: { path: "Downloads\\jogo.exe" },
    };
    expect(
      describeConfirmation({ ...confirmation, highRisk: true }, i18n.t).text,
    ).toMatch(/pode executar um programa.+\n\nDownloads\\jogo\.exe$/);
    expect(describeConfirmation(confirmation, i18n.t).text).toBe(
      "Downloads\\jogo.exe",
    );
  });
});

describe("describePastAction", () => {
  const describePast = (name: string, input: unknown) =>
    describePastAction(name, input, i18n.t);

  it("says the volume, or how much it changed", () => {
    const volume = (input: unknown) => describePast("change_volume", input);
    expect(volume({ level: 30 })).toBe("Volume do computador (30)");
    expect(volume({ level: 0 })).toBe("Volume do computador (0)");
    expect(volume({ change: 10 })).toBe("Volume do computador (+10)");
    expect(volume({ change: -10 })).toBe("Volume do computador (-10)");
    expect(volume({ muted: true })).toBe("Volume do computador");
  });

  it("says what the action touched", () => {
    expect(
      describePast("read_file", { path: "Downloads\\a.pdf", start: 0 }),
    ).toBe("Ler arquivo (Downloads\\a.pdf)");
    expect(describePast("open_website", { url: `x${"a".repeat(300)}` })).toBe(
      `Abrir site (x${"a".repeat(199)}…)`,
    );
    expect(describePast("read_file", { path: "a\u202Efdp.exe" })).toBe(
      "Ler arquivo (a\\u{202e}fdp.exe)",
    );
  });

  it("says how the files ended up", () => {
    const paths = ["Downloads/a.pdf", "b.pdf", "c.pdf"];
    expect(describePast("move_files", { paths, folder: "Documents" })).toBe(
      "Mover arquivos (Downloads/a.pdf e mais 2 → Documents)",
    );
    expect(
      describePast("rename_file", { path: "a.pdf", new_name: "b.pdf" }),
    ).toBe("Renomear (a.pdf → b.pdf)");
    expect(describePast("move_to_recycle_bin", { paths: ["a.pdf"] })).toBe(
      "Mandar para a Lixeira (a.pdf)",
    );
    expect(describePast("move_to_recycle_bin", { paths: [] })).toBe(
      "Mandar para a Lixeira",
    );
  });

  it("shows only the name when there is nothing to say", () => {
    expect(describePast("create_reminder", { text: "bolo" })).toBe(
      "Criar lembrete",
    );
    expect(describePast("read_file", undefined)).toBe("Ler arquivo");
    expect(describePast("read_file", { path: null })).toBe("Ler arquivo");
  });
});

describe("describeRunningAction", () => {
  it("shows the percentage only when the action can measure it", () => {
    const action = { name: "download_file", parameters: { url: "x" } };
    const title = (progress: number | null) =>
      describeRunningAction({ ...action, progress }, i18n.t).title;
    expect(title(null)).toBe("Baixando o arquivo…");
    expect(title(0.999)).toBe("Baixando o arquivo · 99%");
    expect(title(1)).toBe("Baixando o arquivo · 100%");
  });
});

it("every action has a name for while it happens, in every language", () => {
  for (const language of ["pt-BR", "en"]) {
    const { actions, doing } = i18n.getDataByLanguage(language)!
      .translation as unknown as Record<string, Record<string, string>>;
    const names = Object.keys(actions).filter((key) => key !== CONTROLLING.name);
    expect(Object.keys(doing).sort()).toEqual(names.sort());
  }
});
