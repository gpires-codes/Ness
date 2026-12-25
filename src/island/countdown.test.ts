import { expect, it } from "vitest";

import { formatCountdown } from "./countdown";

it.each([
  [60 * 60_000, "60:00"],
  [20 * 60_000 - 1, "20:00"],
  [61_000, "1:01"],
  [1, "0:01"],
  [0, "0:00"],
  [-5_000, "0:00"],
])("formats %i ms as %s", (left, text) => {
  expect(formatCountdown(left)).toBe(text);
});
