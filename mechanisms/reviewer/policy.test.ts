import { describe, expect, test } from "bun:test";
import { governing, policyIn } from "./policy";
import type { ReviewerConfig } from "./select";

const POLICY = (id: string, maxCostUsd = 1): ReviewerConfig => ({
  candidates: [{ model: `openrouter/openai/${id}`, family: "openai", thinking: "high", tools: true, dataScope: "private" }], maxCostUsd, dataScope: "private",
});
const SHA = "a".repeat(40);

describe("policyIn", () => {
  test("reads the reviewer policy of a file, beside the keys other mechanisms own", () => {
    expect(policyIn(JSON.stringify({ checks: { test: "x" }, reviewer: POLICY("a") }))).toEqual({ ok: true, value: POLICY("a") });
  });
  test("a file that certainly names no reviewer has none", () => {
    for (const text of ["{}", '{"checks":{"test":"x"}}']) expect(policyIn(text)).toEqual({ ok: true, value: undefined });
  });
  test.each(["{", "[]", "null", '{"Reviewer":{}}', '{"reviewer":{}}', '{"reviewer":null}', '{"reviewer":{"maxCostUsd":1},"reviewer":{"maxCostUsd":2}}'])(
    "%s is an error, never an absent policy", (text) => expect(policyIn(text).ok).toBe(false));
});

describe("governing", () => {
  test("the base's policy governs, also when the change edits it or deletes it, and the result says so", () => {
    expect(governing(POLICY("a"), SHA, POLICY("a"))).toEqual({ role: POLICY("a"), from: "the review base aaaaaaaaaaaa" });
    for (const working of [POLICY("evil"), POLICY("a", 500), undefined]) {
      const { role, from } = governing(POLICY("a"), SHA, working);
      expect(role).toEqual(POLICY("a"));
      expect(from).toContain("not the working tree");
      expect(from).toContain("commit it, then review against that commit");
    }
  });
  test("a policy that the base does not have yet is used, and the result says where it came from", () => {
    const { role, from } = governing(undefined, SHA, POLICY("a"));
    expect(role).toEqual(POLICY("a"));
    expect(from).toStartWith("the working tree, because the review base aaaaaaaaaaaa has none");
  });
  test("no policy anywhere", () => expect(governing(undefined, SHA, undefined)).toEqual({ from: "none" }));
});
