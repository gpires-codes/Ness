import { describe, expect, it } from "vitest";

import { hiddenHost, splitLinks, withoutLinks } from "./links";

describe("splitLinks", () => {
  it("finds named and bare links", () => {
    expect(
      splitLinks("Veja [o G1](https://g1.globo.com/a?b=1) e https://b.com/x."),
    ).toEqual([
      "Veja ",
      { label: "o G1", url: "https://g1.globo.com/a?b=1" },
      " e ",
      { label: "https://b.com/x", url: "https://b.com/x" },
      ".",
    ]);
  });

  it("knows which parentheses belong to the address", () => {
    const url = "https://pt.wikipedia.org/wiki/Osasco_(clube)";
    expect(splitLinks(`([wiki](${url}))`)).toEqual([
      "(",
      { label: "wiki", url },
      ")",
    ]);
    expect(splitLinks(`Ler site (${url}): feito.`)).toEqual([
      "Ler site (",
      { label: url, url },
      "): feito.",
    ]);
  });

  it("leaves everything else as text", () => {
    for (const text of [
      "",
      "oi",
      "[a](b)",
      "[x](javascript:alert(1))",
      "[x](file:///C:/a.exe)",
      "[x](https://a.com",
    ]) {
      expect(
        splitLinks(text).filter(
          (part) => typeof part !== "string" && !part.url.startsWith("https"),
        ),
      ).toEqual([]);
      expect(withoutLinks(text)).toBe(text);
    }
  });
});

it("withoutLinks keeps only the names", () => {
  expect(
    withoutLinks("Dólar a 5,10 ([bcb.gov.br](https://bcb.gov.br/x))"),
  ).toBe("Dólar a 5,10 (bcb.gov.br)");
});

it("hiddenHost shows where a disguised link goes", () => {
  const host = (label: string, url: string) => hiddenHost({ label, url });
  expect(host("g1.globo.com", "https://www.g1.globo.com/a")).toBeNull();
  expect(host("https://a.com", "https://a.com")).toBeNull();
  expect(host("https://banco.com", "https://mau.com/x")).toBe("mau.com");
  expect(host("Notícia", "https://www.b.com:8080/x")).toBe("b.com:8080");
});
