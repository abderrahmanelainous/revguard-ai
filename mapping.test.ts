import { test, expect } from "vitest";
import { project, approved } from "./mapping";
test("scaled translation", () =>
  expect(project([1, 0, 0, 1, 5, 2], 2, 2)).toBe("1,0,0,1,10,4"));
test("review gate", () => {
  expect(approved([{ status: "corrected" }])).toBe(false);
  expect(approved([{ status: "approved" }])).toBe(true);
});
