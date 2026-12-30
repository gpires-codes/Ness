import { describe, expect, it } from "vitest";

import { completeMarkdown, plainText } from "./markdown";

describe("plainText", () => {
  it("leaves the words and takes the symbols away", () => {
    expect(
      plainText("# Dólar\n\nEstá a **5,10** ([bcb.gov.br](https://bcb.gov.br/x))."),
    ).toBe("Dólar\n\nEstá a 5,10 (bcb.gov.br).");
    expect(plainText("Rode `npm i`:\n\n```sh\nnpm i\n```")).toBe(
      "Rode npm i:\n\nnpm i",
    );
  });

  it("keeps lists, tables and lines readable", () => {
    expect(plainText("- a\n- b\n  - c")).toBe("• a\n• b\n• c");
    expect(plainText("3. a\n4. b")).toBe("3. a\n4. b");
    expect(plainText("| a | b |\n|---|---|\n| 1 | 2 |")).toBe("a · b\n1 · 2");
    expect(plainText("um\ndois")).toBe("um\ndois");
  });

  it("does not take common text for formatting", () => {
    for (const text of [
      "",
      "2 * 3 * 4 = 24",
      "de ~5 a ~10, ou 10~20 e 30~40",
      "nome_de_arquivo.txt",
      "a < b e <b>c</b>",
    ]) {
      expect(plainText(text)).toBe(text);
    }
  });

  it("keeps the backslashes of Windows paths", () => {
    for (const text of [
      "Está em C:\\Users\\ana\\.ssh e em C:\\Users\\ana\\_x\\-y.",
      "C:\\Users\\Ana Maria\\_privado\\a.txt",
      "C:\\Users\\ana\\*.txt",
      "\\\\servidor\\_pasta",
      "Downloads\\.config",
    ]) {
      expect(plainText(text)).toBe(text);
    }
    expect(plainText("**C:\\a\\.b**")).toBe("C:\\a\\.b");
    // Aqui a barra é mesmo do Markdown.
    expect(plainText("snake\\_case e 1\\. x")).toBe("snake_case e 1. x");
  });

  it("is fast with a lot of backslashes", () => {
    const start = performance.now();
    plainText(`C:\\${"\\".repeat(5_000)}`);
    expect(performance.now() - start).toBeLessThan(1_000);
  });
});

describe("completeMarkdown", () => {
  it("never shows a symbol that is still open", () => {
    const text = "Oi, **Ana**, veja `a b` e [o site](https://a.com/x) *já*.";
    for (let end = 1; end <= text.length; end += 1) {
      const shown = plainText(completeMarkdown(text.slice(0, end)));
      expect(shown).not.toMatch(/[*`\]()]|https/);
    }
  });
});
