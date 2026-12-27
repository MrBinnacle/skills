import { describe, expect, test } from "bun:test";
import { finalizeReview, newReviewId, type Outcome, renderReview, type Submission } from "./review";

const META = {
  model: "openrouter/openai/gpt-5.5",
  base: "HEAD",
  head: "abc1234",
  receipt: { base: "a".repeat(40), head: "a".repeat(40), tree: "t".repeat(40) },
  selection: { requested: "openrouter/openai/gpt-5.5", thinking: "high", reason: "first qualified candidate", rejected: [{ model: "openrouter/anthropic/x", why: "same family as the author (anthropic)" }], limits: { maxCostUsd: 1, dataScope: "public", maxRetries: 2 } },
};
const OK: Outcome = { observed: { models: ["openrouter/openai/gpt-5.5"], thinking: ["high"], costSource: "provider" }, cost: 0.12, current: true };

function submission(n: number): Submission {
  return {
    status: "nominal",
    filesRead: ["src/a.ts"],
    findings: Array.from({ length: n }, (_, i) => ({
      severity: "major" as const,
      file: "src/a.ts",
      line: 10 + i,
      evidence: `line ${10 + i}: return x`,
      disposition: "fix-now" as const,
      reasoning: "Wrong value returned.",
      whatWouldChangeIt: "A caller that relies on it.",
    })),
  };
}

describe("finalizeReview", () => {
  test("finding ids are assigned by the extension and namespaced by review, so two reviews never collide", () => {
    const a = finalizeReview({ ...META, reviewId: newReviewId() }, submission(3));
    const b = finalizeReview({ ...META, reviewId: newReviewId() }, submission(3));
    const ids = [...a.findings, ...b.findings].map((f) => f.id);
    expect(new Set(ids).size).toBe(6);
    expect(a.findings[0].id.startsWith(a.reviewId)).toBe(true);
  });

  test("a reviewer that never submitted yields a blocked review with no findings, not an empty clean one", () => {
    const review = finalizeReview({ ...META, reviewId: "Rtest" }, undefined);
    expect(review.status).toBe("blocked");
    expect(review.statusReason).toContain("submit");
    expect(review.findings).toEqual([]);
  });

  test("a blocked review carries the diagnostics it was given, so the cause is visible", () => {
    const review = finalizeReview({ ...META, reviewId: "Rtest" }, undefined, "active tools: read, ls; last text: I cannot find the tool");
    expect(review.statusReason).toContain("active tools: read, ls");
  });
});

describe("finalizeReview with session facts", () => {
  test("a clean submission with a current tree stays nominal and carries the receipt", () => {
    const r = finalizeReview({ ...META, reviewId: "Rt" }, submission(0), undefined, OK);
    expect(r.status).toBe("nominal");
    expect(r.receipt.tree).toBe("t".repeat(40));
    expect(r.cost).toBe(0.12);
  });
  test("content that changed during the review turns nominal into degraded, never a pass", () => {
    const r = finalizeReview({ ...META, reviewId: "Rt" }, submission(0), undefined, { ...OK, current: false });
    expect(r.status).toBe("degraded");
    expect(r.statusReason).toContain("changed during the review");
    const blocked = finalizeReview({ ...META, reviewId: "Rt" }, { ...submission(0), status: "blocked" }, undefined, { ...OK, current: false });
    expect(blocked.status).toBe("blocked");
  });
  test.each<[Partial<Outcome>, string]>([
    [{ aborted: true }, "cancelled"],
    [{ providerError: "boom" }, "boom"],
    [{ overBudget: 1.5 }, "stop threshold"],
  ])("a terminal failure blocks an otherwise nominal submission and keeps its findings: %j", (facts, why) => {
    const r = finalizeReview({ ...META, reviewId: "Rt" }, submission(1), undefined, { ...OK, ...facts });
    expect(r.status).toBe("blocked");
    expect(r.statusReason).toContain(why);
    expect(r.findings).toHaveLength(1);
  });
  test("a cut diff or a failed re-check never comes out nominal", () => {
    expect(finalizeReview({ ...META, reviewId: "Rt" }, submission(0), undefined, { ...OK, truncated: true }).status).toBe("degraded");
    const hidden = (paths: string[]) => finalizeReview({ ...META, reviewId: "Rh" }, submission(0), undefined, { ...OK, hidden: paths });
    expect(hidden([]).status).toBe("nominal");
    expect(hidden(["auth.js"]).status).toBe("degraded");
    expect(hidden(["auth.js"]).statusReason).toContain("auth.js");
    expect(hidden(["1", "2", "3", "4", "5", "6", "7"]).statusReason).toContain("5 and 2 more");
    const r = finalizeReview({ ...META, reviewId: "Rt" }, submission(0), undefined, { ...OK, current: false, recheckFailed: "git failed" });
    expect(r.status).toBe("degraded");
    expect(r.statusReason).toContain("git failed");
  });
  test("a response from another family blocks even a submitted review", () => {
    const r = finalizeReview({ ...META, reviewId: "Rt" }, submission(1), undefined, { ...OK, foreign: "openrouter/anthropic/claude" });
    expect(r.status).toBe("blocked");
    expect(r.findings).toHaveLength(1);
  });
  test.each<[Partial<Outcome>, string]>([
    [{ aborted: true }, "cancelled"],
    [{ providerError: "402 Payment Required" }, "No other candidate was tried"],
    [{ overBudget: 2.5 }, "maxCostUsd"],
  ])("no submission after %j says why", (facts, why) => {
    const r = finalizeReview({ ...META, reviewId: "Rt" }, undefined, undefined, { ...OK, ...facts });
    expect(r.status).toBe("blocked");
    expect(r.statusReason).toContain(why);
  });
});

describe("renderReview", () => {
  test("the report shows every finding's id, severity, location and disposition, and the status line", () => {
    const review = finalizeReview({ ...META, reviewId: "Rtest" }, submission(2));
    const text = renderReview(review);
    for (const f of review.findings) expect(text).toContain(f.id);
    expect(text).toContain("src/a.ts:11");
    expect(text).toContain("fix-now");
    expect(text).toContain("status: nominal");
    expect(text).toContain(`tree ${"t".repeat(40)}`);
    expect(text).toContain("rejected openrouter/anthropic/x: same family");
    expect(text).toContain("reviewer cost: $0.0000 (no response)");
    expect(text).toContain("maxCostUsd 1 (stop threshold), dataScope public, retries 2");
  });
});
