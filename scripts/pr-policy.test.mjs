import { expect, test } from "vitest";
import { allowed } from "./pr-policy.mjs";

test.each([
  ["dev", "feature/login", true, true],
  ["dev", "fix/cleanup", false, true],
  ["main", "dev", true, true],
  ["main", "dev", false, false],
  ["main", "feature/login", true, false],
  ["dev", "main", true, false],
  ["other", "feature/login", true, false],
])("%s from %s (same repository %s)", (base, head, local, expected) => {
  expect(allowed(base, head, local)).toBe(expected);
});
