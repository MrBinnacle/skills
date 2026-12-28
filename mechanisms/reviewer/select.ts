import { asName } from "../shared/name";

// Which model reviews: an ordered, operator-qualified candidate list, filtered at invocation and
// picked deterministically. No model call decides; no rejected candidate is used as a fallback.

export const THINKING_LEVELS = ["off", "minimal", "low", "medium", "high", "xhigh", "max"] as const;
export type Thinking = (typeof THINKING_LEVELS)[number];
/** Ordered: a candidate cleared for "private" may also see "public" content. */
export const DATA_SCOPES = ["public", "private"] as const;
export type DataScope = (typeof DATA_SCOPES)[number];

export interface Candidate {
  /** `<provider>/<model id>` as Pi's registry knows it, e.g. `openrouter/openai/gpt-5.5`. */
  model: string;
  /** The vendor whose weights answer; must equal what `familyOf` derives from `model`. */
  family: string;
  thinking: Thinking;
  /** The operator checked that the model calls tools: the review ends with a submit_review call. */
  tools: boolean;
  /** The most sensitive content this candidate may receive. */
  dataScope: DataScope;
}

export interface ReviewerConfig {
  candidates: Candidate[];
  /**
   * Shared by every candidate. The review is stopped, blocked, at the first response after the
   * child session has cost more than this: a stop threshold, not a hard cap, so the overshoot is
   * at most one response. The OpenRouter key's own limit is the hard cap.
   */
  maxCostUsd: number;
  /** How sensitive this project's content is. Defaults to "private". */
  dataScope: DataScope;
}

/** The part of a Pi model this module reads. */
export interface ModelInfo {
  provider: string;
  id: string;
  reasoning: boolean;
  thinkingLevelMap?: Partial<Record<string, string | null>>;
  contextWindow: number;
  cost: { input: number; output: number };
}

export interface Registry<M extends ModelInfo> {
  find(provider: string, id: string): M | undefined;
  hasConfiguredAuth(model: M): boolean;
}

export type Parsed<T> = { ok: true; value: T } | { ok: false; error: string };

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const ROLE_KEYS = ["candidates", "maxCostUsd", "dataScope"];
const CANDIDATE_KEYS = ["model", "family", "thinking", "tools", "dataScope"];
/** A key this module would ignore is refused, so no approval in the file is silently dropped. */
const unknownKey = (o: Record<string, unknown>, known: string[]) => Object.keys(o).find((k) => !known.includes(k));

export function splitModel(ref: string): { provider: string; id: string } | undefined {
  const slash = ref.indexOf("/");
  if (slash <= 0 || slash === ref.length - 1) return undefined;
  return { provider: ref.slice(0, slash), id: ref.slice(slash + 1) };
}

/** Validates the `reviewer` key of `.pi/engineering-env.json`. */
export function parseReviewerConfig(raw: unknown): Parsed<ReviewerConfig> {
  const fail = (error: string): Parsed<ReviewerConfig> => ({ ok: false, error: `reviewer: ${error}` });
  if (!isObject(raw)) return fail("must be an object");
  const extra = unknownKey(raw, ROLE_KEYS);
  if (extra !== undefined) return fail(`unknown key ${asName(extra)}; known keys: ${ROLE_KEYS.join(", ")}`);
  const { candidates, maxCostUsd, dataScope = "private" } = raw;
  if (!Array.isArray(candidates) || candidates.length === 0) return fail("candidates must be a non-empty array");
  if (typeof maxCostUsd !== "number" || !Number.isFinite(maxCostUsd) || maxCostUsd <= 0) {
    return fail("maxCostUsd must be a positive number of US dollars");
  }
  if (!DATA_SCOPES.includes(dataScope as DataScope)) return fail(`dataScope must be one of ${DATA_SCOPES.join(", ")}`);
  const out: Candidate[] = [];
  for (const [i, c] of candidates.entries()) {
    const at = `candidates[${i}]`;
    if (!isObject(c)) return fail(`${at} must be an object`);
    const extraKey = unknownKey(c, CANDIDATE_KEYS);
    if (extraKey !== undefined) return fail(`${at} has unknown key ${asName(extraKey)}; the budget is the role-wide maxCostUsd`);
    if (typeof c.model !== "string" || !splitModel(c.model)) return fail(`${at}.model must be "<provider>/<model id>"`);
    if (typeof c.family !== "string" || !c.family) return fail(`${at}.family must be a non-empty string`);
    if (!THINKING_LEVELS.includes(c.thinking as Thinking)) return fail(`${at}.thinking must be one of ${THINKING_LEVELS.join(", ")}`);
    if (typeof c.tools !== "boolean") return fail(`${at}.tools must be true or false`);
    if (!DATA_SCOPES.includes(c.dataScope as DataScope)) return fail(`${at}.dataScope must be one of ${DATA_SCOPES.join(", ")}`);
    out.push({ model: c.model, family: c.family, thinking: c.thinking as Thinking, tools: c.tools, dataScope: c.dataScope as DataScope });
  }
  return { ok: true, value: { candidates: out, maxCostUsd, dataScope: dataScope as DataScope } };
}

// Pi provider ids that serve one vendor's own models.
const DIRECT: Record<string, string> = {
  anthropic: "anthropic",
  openai: "openai",
  "openai-codex": "openai",
  google: "google",
  "google-vertex": "google",
  "google-gemini-cli": "google",
  xai: "x-ai",
  mistral: "mistralai",
  deepseek: "deepseek",
  moonshotai: "moonshotai",
  zai: "z-ai",
};
// Aggregators: the vendor is the first segment of the model id, as OpenRouter names it.
const AGGREGATORS = new Set(["openrouter"]);
// Vendor segments that are routers, not weights.
const ROUTERS = new Set(["openrouter"]);
// A concrete OpenRouter id is `<vendor>/<model>`. An alias (`~anthropic/...`) or a preset (`@...`)
// is a selector: the weights it reaches are known only from the routed `responseModel`.
const CONCRETE = /^([a-z0-9][a-z0-9-]*)\/[^/~@]+$/;

/**
 * The vendor whose weights produced a response, or undefined when it cannot be known: an
 * unknown provider, a router such as `openrouter/auto-code`, or an alias or preset id.
 */
export function familyOf(provider: string, modelId: string): string | undefined {
  if (AGGREGATORS.has(provider)) {
    const vendor = CONCRETE.exec(modelId)?.[1];
    return vendor && !ROUTERS.has(vendor) ? vendor : undefined;
  }
  return DIRECT[provider];
}

/** The part of an assistant message this module reads. */
export interface Responder {
  provider: string;
  model: string;
  responseModel?: string;
  stopReason?: string;
}

/** The family of one response: OpenRouter reports the model a router chose as `responseModel`. */
export const responderFamily = (m: Responder) => familyOf(m.provider, m.responseModel || m.model);

/**
 * Every family that answered on this session branch. A response whose family is unknown makes
 * the whole answer unknown, because the reviewer could then share weights with the author.
 * With no responses yet, the selected model stands in.
 */
export function implementerFamilies(responses: readonly Responder[], selected?: { provider: string; id: string }): Parsed<string[]> {
  const answered = responses.filter((m) => m.stopReason !== "error");
  if (answered.length === 0) {
    const family = selected && familyOf(selected.provider, selected.id);
    return family ? { ok: true, value: [family] } : { ok: false, error: `the implementer's model family is unknown (${selected ? asName(`${selected.provider}/${selected.id}`) : "no model"})` };
  }
  const families = new Set<string>();
  for (const m of answered) {
    const family = responderFamily(m);
    if (!family) return { ok: false, error: `a response on this branch came from ${asName(`${m.provider}/${m.responseModel || m.model}`)}, whose family is unknown` };
    families.add(family);
  }
  return { ok: true, value: [...families].sort() };
}

export interface Rejection {
  model: string;
  why: string;
}

export type Selection<M> =
  | { ok: true; candidate: Candidate; model: M; reason: string; rejected: Rejection[] }
  | { ok: false; reason: string; rejected: Rejection[] };

/** Brief characters to tokens, plus room for the files the reviewer reads. */
export const neededTokens = (briefChars: number) => Math.ceil(briefChars / 3) + 64_000; // shortcut: a character heuristic, not a tokenizer; replace if a candidate is rejected near its limit

/** First candidate that passes every check, in config order. */
export function selectReviewer<M extends ModelInfo>(
  config: ReviewerConfig,
  registry: Registry<M>,
  implementer: Parsed<string[]>,
  briefChars: number,
): Selection<M> {
  const rejected: Rejection[] = [];
  if (!implementer.ok) {
    return { ok: false, reason: `No reviewer can be shown to differ from the author: ${implementer.error}.`, rejected };
  }
  for (const c of config.candidates) {
    const why = check(c, config, registry, implementer.value, briefChars);
    if (typeof why === "string") rejected.push({ model: c.model, why });
    else {
      return {
        ok: true,
        candidate: c,
        model: why,
        reason: `first qualified candidate; author families: ${implementer.value.join(", ")}`,
        rejected,
      };
    }
  }
  return { ok: false, reason: "No configured reviewer candidate qualifies.", rejected };
}

function check<M extends ModelInfo>(c: Candidate, config: ReviewerConfig, registry: Registry<M>, authors: string[], briefChars: number): string | M {
  const need = neededTokens(briefChars);
  const { provider, id } = splitModel(c.model)!;
  const derived = familyOf(provider, id);
  if (!derived) return "its family cannot be derived from the model id";
  if (derived !== c.family) return `configured family ${asName(c.family)} but the model id says "${derived}"`;
  if (authors.includes(derived)) return `same family as the author (${derived})`;
  if (!c.tools) return "not declared to call tools";
  if (DATA_SCOPES.indexOf(c.dataScope) < DATA_SCOPES.indexOf(config.dataScope)) {
    return `cleared for ${c.dataScope} content; this project is ${config.dataScope}`;
  }
  const model = registry.find(provider, id);
  if (!model) return "not in Pi's model registry";
  if (!registry.hasConfiguredAuth(model)) return `no credentials for ${asName(provider)}`;
  if (model.thinkingLevelMap?.[c.thinking] === null || (c.thinking !== "off" && !model.reasoning)) {
    return `thinking "${c.thinking}" is not supported`;
  }
  if (model.contextWindow < need) return `context window ${model.contextWindow} is below the ${need} tokens this review needs`;
  if (!(model.cost.input > 0 && model.cost.output > 0)) return "no catalog price, so the cost ceiling cannot be applied";
  if ((Math.ceil(briefChars / 3) * model.cost.input) / 1e6 >= config.maxCostUsd) return `reading the brief once would reach maxCostUsd ${config.maxCostUsd}`;
  return model;
}
