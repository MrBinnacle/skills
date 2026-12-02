import { describe, expect, test } from "bun:test";
import {
  type Candidate,
  familyOf,
  implementerFamilies,
  type ModelInfo,
  parseReviewerConfig,
  type ReviewerConfig,
  selectReviewer,
} from "./select";

const model = (provider: string, id: string, over: Partial<ModelInfo> = {}): ModelInfo => ({
  provider,
  id,
  reasoning: true,
  contextWindow: 400_000,
  cost: { input: 1, output: 10 },
  ...over,
});

function registry(models: ModelInfo[], noAuth: string[] = []) {
  return {
    find: (p: string, id: string) => models.find((m) => m.provider === p && m.id === id),
    hasConfiguredAuth: (m: ModelInfo) => !noAuth.includes(m.provider),
  };
}

const cand = (m: string, family: string, over: Partial<Candidate> = {}): Candidate => ({
  model: m,
  family,
  thinking: "high",
  tools: true,
  dataScope: "private",
  ...over,
});
const config = (candidates: Candidate[], over: Partial<ReviewerConfig> = {}): ReviewerConfig => ({
  candidates,
  maxCostUsd: 2,
  dataScope: "private",
  ...over,
});
const author = (...f: string[]) => ({ ok: true as const, value: f });

const GPT = "openrouter/openai/gpt-5.5";
const GROK = "openrouter/x-ai/grok-4.7";
const OPUS = "openrouter/anthropic/claude-opus-5.5";
const reg = registry([model("openrouter", "openai/gpt-5.5"), model("openrouter", "x-ai/grok-4.7"), model("openrouter", "anthropic/claude-opus-5.5")]);

describe("familyOf", () => {
  test.each([
    ["openrouter", "openai/gpt-5.5", "openai"],
    ["openrouter", "~anthropic/claude-opus-latest", undefined],
    ["openrouter", "@preset/reviewer", undefined],
    ["openrouter", "openai/gpt-5.5:batch", "openai"],
    ["anthropic", "claude-opus-5-5", "anthropic"],
    ["openai-codex", "gpt-5.5", "openai"],
    ["openrouter", "openrouter/auto-code", undefined],
    ["openrouter", "auto", undefined],
    ["lmstudio", "qwen", undefined],
  ])("%s/%s -> %s", (p, id, want) => expect(familyOf(p, id)).toBe(want));
});

describe("implementerFamilies", () => {
  test("uses the routed model OpenRouter reports, not the router id", () => {
    const r = implementerFamilies([{ provider: "openrouter", model: "openrouter/auto-code", responseModel: "anthropic/claude-sonnet-5" }]);
    expect(r).toEqual({ ok: true, value: ["anthropic"] });
  });
  test("a router or alias response with no routed model reported is unknown", () => {
    expect(implementerFamilies([{ provider: "openrouter", model: "openrouter/auto-code" }]).ok).toBe(false);
    expect(implementerFamilies([{ provider: "openrouter", model: "~anthropic/claude-opus-latest" }]).ok).toBe(false);
    expect(implementerFamilies([], { provider: "openrouter", id: "~anthropic/claude-opus-latest" }).ok).toBe(false);
  });
  test("an alias with its routed model reported is that model's family", () => {
    const r = implementerFamilies([{ provider: "openrouter", model: "~anthropic/claude-opus-latest", responseModel: "anthropic/claude-opus-5.5" }]);
    expect(r).toEqual({ ok: true, value: ["anthropic"] });
  });
  test("collects every family on the branch and ignores errored responses", () => {
    const r = implementerFamilies([
      { provider: "anthropic", model: "claude-opus-5-5" },
      { provider: "openrouter", model: "openai/gpt-5.5" },
      { provider: "openrouter", model: "openrouter/auto", stopReason: "error" },
    ]);
    expect(r).toEqual({ ok: true, value: ["anthropic", "openai"] });
  });
  test("with no responses yet the selected model stands in, and a virtual one is unknown", () => {
    expect(implementerFamilies([], { provider: "anthropic", id: "claude-opus-5-5" })).toEqual({ ok: true, value: ["anthropic"] });
    expect(implementerFamilies([], { provider: "openrouter", id: "openrouter/auto-code" }).ok).toBe(false);
  });
});

describe("selectReviewer", () => {
  test("picks the first qualified candidate in config order, deterministically", () => {
    const c = config([cand(GPT, "openai"), cand(GROK, "x-ai")]);
    const a = selectReviewer(c, reg, author("anthropic"), 1000);
    const b = selectReviewer(c, reg, author("anthropic"), 1000);
    expect(a.ok && a.candidate.model).toBe(GPT);
    expect(b.ok && b.candidate.model).toBe(GPT);
    const flipped = selectReviewer(config([cand(GROK, "x-ai"), cand(GPT, "openai")]), reg, author("anthropic"), 1000);
    expect(flipped.ok && flipped.candidate.model).toBe(GROK);
  });

  test("skips the author's family and never falls back to it", () => {
    const s = selectReviewer(config([cand(OPUS, "anthropic"), cand(GPT, "openai")]), reg, author("anthropic"), 1000);
    expect(s.ok && s.candidate.model).toBe(GPT);
    expect(s.rejected).toEqual([{ model: OPUS, why: "same family as the author (anthropic)" }]);
    const only = selectReviewer(config([cand(OPUS, "anthropic")]), reg, author("anthropic"), 1000);
    expect(only.ok).toBe(false);
  });

  test("an unknown author family blocks before any candidate is tried", () => {
    const s = selectReviewer(config([cand(GPT, "openai")]), reg, { ok: false, error: "x" }, 1000);
    expect(s.ok).toBe(false);
    expect(s.reason).toContain("differ from the author");
  });

  test.each<[string, Candidate, ReturnType<typeof registry> | undefined, Partial<ReviewerConfig>, string]>([
    ["router family", cand("openrouter/openrouter/auto-code", "openrouter"), undefined, {}, "cannot be derived"],
    ["mislabelled family", cand(GPT, "x-ai"), undefined, {}, "the model id says \"openai\""],
    ["no tools", cand(GPT, "openai", { tools: false }), undefined, {}, "not declared to call tools"],
    ["data scope", cand(GPT, "openai", { dataScope: "public" }), undefined, {}, "cleared for public"],
    ["not in registry", cand("openrouter/openai/gpt-9", "openai"), undefined, {}, "not in Pi's model registry"],
    ["no auth", cand(GPT, "openai"), registry([model("openrouter", "openai/gpt-5.5")], ["openrouter"]), {}, "no credentials"],
    ["thinking unsupported", cand(GPT, "openai"), registry([model("openrouter", "openai/gpt-5.5", { thinkingLevelMap: { high: null } })]), {}, "thinking \"high\""],
    ["no reasoning", cand(GPT, "openai"), registry([model("openrouter", "openai/gpt-5.5", { reasoning: false })]), {}, "thinking \"high\""],
    ["off explicitly unsupported", cand(GPT, "openai", { thinking: "off" }), registry([model("openrouter", "openai/gpt-5.5", { thinkingLevelMap: { off: null } })]), {}, "thinking \"off\""],
    ["small context", cand(GPT, "openai"), registry([model("openrouter", "openai/gpt-5.5", { contextWindow: 32_000 })]), {}, "context window"],
    ["no price", cand(GPT, "openai"), registry([model("openrouter", "openai/gpt-5.5", { cost: { input: 0, output: 0 } })]), {}, "no catalog price"],
    ["over budget", cand(GPT, "openai"), undefined, { maxCostUsd: 0.0000001 }, "reach maxCostUsd"],
  ])("rejects: %s", (_name, c, r, over, why) => {
    const s = selectReviewer(config([c], over), r ?? reg, author("anthropic"), 1000);
    expect(s.ok).toBe(false);
    expect(s.rejected[0].why).toContain(why);
  });

  test("thinking off needs no reasoning support; a public project accepts a public-cleared candidate", () => {
    const r = registry([model("openrouter", "openai/gpt-5.5", { reasoning: false })]);
    const s = selectReviewer(config([cand(GPT, "openai", { thinking: "off", dataScope: "public" })], { dataScope: "public" }), r, author("anthropic"), 1000);
    expect(s.ok).toBe(true);
  });
});

describe("parseReviewerConfig", () => {
  const good = { candidates: [cand(GPT, "openai")], maxCostUsd: 1 };
  test("accepts a valid config and defaults dataScope to private", () => {
    const p = parseReviewerConfig(good);
    expect(p.ok && p.value.dataScope).toBe("private");
  });
  test.each([
    [{}, "candidates"],
    [{ ...good, candidates: [] }, "candidates"],
    [{ ...good, maxCostUsd: 0 }, "maxCostUsd"],
    [{ ...good, dataScope: "secret" }, "dataScope"],
    [{ ...good, candidates: [{ ...good.candidates[0], model: "gpt" }] }, "model"],
    [{ ...good, candidates: [{ ...good.candidates[0], thinking: "huge" }] }, "thinking"],
    [{ ...good, candidates: [{ ...good.candidates[0], tools: "yes" }] }, "tools"],
    [{ ...good, candidates: [{ ...good.candidates[0], dataScope: undefined }] }, "dataScope"],
    [{ ...good, candidates: [{ ...good.candidates[0], family: "" }] }, "family"],
    [{ ...good, budget: 2 }, "unknown key"],
    [{ ...good, candidates: [{ ...good.candidates[0], maxCostUsd: 0.5 }] }, "role-wide maxCostUsd"],
  ])("refuses %j", (raw, word) => {
    const p = parseReviewerConfig(raw);
    expect(p.ok).toBe(false);
    expect(!p.ok && p.error).toContain(word);
  });
});
