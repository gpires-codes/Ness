import { expect, it } from "vitest";

import { hiddenHost, isWebAddress } from "./links";

it("isWebAddress accepts only what a browser opens", () => {
  expect(isWebAddress("https://a.com/x?b=1")).toBe(true);
  for (const url of [
    undefined,
    "",
    "b",
    "https://",
    "javascript:alert(1)",
    "file:///C:/a.exe",
    "mailto:a@b.com",
  ]) {
    expect(isWebAddress(url)).toBe(false);
  }
});

it("hiddenHost shows where a disguised link goes", () => {
  const host = (label: string, url: string) => hiddenHost({ label, url });
  expect(host("g1.globo.com", "https://www.g1.globo.com/a")).toBeNull();
  expect(host("https://a.com", "https://a.com")).toBeNull();
  expect(host("https://banco.com", "https://mau.com/x")).toBe("mau.com");
  expect(host("Notícia", "https://www.b.com:8080/x")).toBe("b.com:8080");
});
