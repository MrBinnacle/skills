/** Packet format v1: manifest extraction and structure rules. Pure; no Pi imports, no I/O. */
import { parseUniqueJson } from "../shared/text";

export const START = "<!-- SESSION-PACKET-V1";
export const END = "SESSION-PACKET-V1 -->";

/** A packet-format violation that makes the whole packet unreadable. */
export class PacketError extends Error {}

// Manifest keys stay snake_case: packets must remain readable by validate_packet.py.
export type Manifest = Record<string, unknown>;

export function extract(text: string): Manifest {
  const start = text.indexOf(START);
  const end = text.indexOf(END);
  if (start < 0 || end < 0 || end <= start) throw new PacketError("packet markers are absent or out of order");
  const raw = text.slice(start + START.length, end).trim();
  let data: unknown;
  try {
    data = parseUniqueJson(raw);
  } catch (e) {
    throw new PacketError(`manifest is not valid JSON: ${(e as Error).message}`);
  }
  if (typeof data !== "object" || data === null || Array.isArray(data)) {
    throw new PacketError("manifest must be a JSON object");
  }
  return data as Manifest;
}

const REQUIRED = [
  "packet_version", "packet_id", "created_at", "repository", "tests",
  "skills_dispatched", "objective", "next_action", "scope", "blockers",
  "wake_conditions", "failed_approaches", "claims", "references",
];

/** Published token shapes. Keep the same list in validate_packet.py (im-up and im-down). */
const SECRET_PATTERNS = [
  /(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{16,}/,
  /gh[pousr]_[A-Za-z0-9]{20,}/,
  /github_pat_[A-Za-z0-9]{22}/,
  /ghs_[0-9]+_eyJ[A-Za-z0-9_-]{10,}/,
  /(?<![A-Za-z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Za-z0-9])/,
  /(?:xox[a-z]|xapp)-[0-9]+-[A-Za-z0-9-]{20,}/,
  /-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----/,
  /(?<![A-Za-z0-9])glpat-[A-Za-z0-9_-]{20,}/,
  /(?<![A-Za-z0-9])npm_[A-Za-z0-9]{36}/,
  /(?<![A-Za-z0-9])AIza[A-Za-z0-9_-]{35}/,
  /(?<![A-Za-z0-9])[sr]k_live_[A-Za-z0-9]{16,}/,
];
/**
 * The branch store's pre-commit scan adds contact addresses: the store bypasses the repository's
 * own hooks, so this scan is the gate on the bytes it commits.
 */
const CONTACT_PATTERNS = [/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/];

/** Text in which one path reads the same in either slash form, in JSON or not, and in Git Bash form (`/c/x`). */
const plainPaths = (text: string): string => text.replace(/[\\/]+/g, "/").replace(/(?<![a-z0-9])([a-z]):\//gi, "/$1/").toLowerCase();

/**
 * Refusals for bytes about to be committed to the branch store: secrets, contact addresses, and
 * any of `folders`, absolute paths that name this machine or its user.
 */
export function publishScan(text: string, folders: readonly string[] = []): string[] {
  const errors: string[] = [];
  const plain = plainPaths(text);
  for (const folder of new Set(folders.map((path) => plainPaths(path).replace(/\/$/, "")))) {
    if (folder.length < 3) continue; // a root folder names nobody
    const found = new RegExp(`(?<![\\w.~-])${folder.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![\\w-])`);
    if (!found.test(plain)) continue;
    errors.push("an absolute path of this machine detected: write paths relative to the repository root");
    break; // one folder can hold another, and the message is the same
  }
  for (const pattern of SECRET_PATTERNS) if (pattern.test(text)) errors.push("possible secret detected");
  for (const pattern of CONTACT_PATTERNS) if (pattern.test(text)) errors.push("email address or contact string detected");
  return errors;
}

export const PARKED_KINDS = ["branch-exists", "remote-branch-exists", "stash-exists", "worktree-exists"] as const;
const STASH_SHA = /^[0-9a-f]{7,64}$/i;
const STASH_INDEX = /^stash@\{\d+\}$/;

/** Structure of `parked[]`. Checked only when the manifest carries the key, so older packets are unaffected. */
function validateParked(data: Manifest): string[] {
  if (!("parked" in data)) return [];
  if (!Array.isArray(data.parked)) return ["parked must be an array"];
  const errors: string[] = [];
  data.parked.forEach((raw, i) => {
    const entry = obj(raw);
    const kind = entry.kind;
    if (typeof kind !== "string" || !(PARKED_KINDS as readonly string[]).includes(kind)) {
      errors.push(`parked[${i}].kind must be one of ${PARKED_KINDS.join(", ")}`);
    }
    if (typeof entry.ref !== "string" || !nonempty(entry.ref) || typeof entry.reason !== "string" || !nonempty(entry.reason)) {
      errors.push(`parked[${i}] lacks ref or reason`);
      return;
    }
    if (kind === "stash-exists" && !STASH_SHA.test(entry.ref)) {
      errors.push(
        STASH_INDEX.test(entry.ref)
          ? `parked[${i}] stash-exists ref ${entry.ref} renumbers when a stash is pushed or dropped; ` +
              `record its commit SHA instead: git rev-parse ${entry.ref}`
          : `parked[${i}] stash-exists ref must be a stash commit SHA of at least 7 hex characters`,
      );
    }
  });
  return errors;
}

const SECTIONS = ["## Narrative", "## Decisions", "## What We Tried", "## Resume Bootstrap"];
const ISO_8601 = /^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?$/;

function nonempty(value: unknown): boolean {
  if (value === null || value === undefined || value === "") return false;
  if (Array.isArray(value)) return value.length > 0;
  if (typeof value === "object") return Object.keys(value).length > 0;
  return true;
}

function obj(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : {};
}

function list(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

const OBJECT_FIELDS = ["repository", "skills_dispatched", "next_action", "scope"];
const ARRAY_FIELDS = ["tests", "blockers", "wake_conditions", "failed_approaches", "claims", "references"];

/**
 * Fields of the wrong JSON type. A claim or test in the wrong container is one that no later rule
 * reads, so a packet with such a field is refused before anything else is checked (MRB-372). An
 * empty array or object is sound, and an absent field is reported by the required-field rule.
 */
export function containerErrors(data: Manifest): string[] {
  const errors: string[] = [];
  const isObject = (value: unknown) => typeof value === "object" && value !== null && !Array.isArray(value);
  for (const key of OBJECT_FIELDS) if (key in data && !isObject(data[key])) errors.push(`${key} must be an object`);
  for (const key of ARRAY_FIELDS) if (key in data && !Array.isArray(data[key])) errors.push(`${key} must be an array`);
  for (const key of ["tests", "claims"]) {
    list(data[key]).forEach((item, i) => {
      if (!isObject(item)) errors.push(`${key}[${i}] must be an object`);
    });
  }
  return errors;
}

/** `repository.tree_digest`, as digest.ts writes it. */
export const TREE_DIGEST = /^v1:[0-9a-f]{64}$/;

export const SCAFFOLD_MARKER = "__REQUIRED__";
const PLACEHOLDER_TOKENS = ["TODO", "TBD"];
const LIST_PREFIX = /^\s*(?:[-*+]\s+|\d+[.)]\s+|>\s*)*/;

function stripChars(s: string, chars: string): string {
  let a = 0;
  let b = s.length;
  while (a < b && chars.includes(s[a]!)) a++;
  while (b > a && chars.includes(s[b - 1]!)) b--;
  return s.slice(a, b);
}

/** The bare token, if `s` is a placeholder token and nothing else. */
function asToken(s: string): string | undefined {
  const candidate = stripChars(s.trim(), ":.").trim().toUpperCase();
  return PLACEHOLDER_TOKENS.includes(candidate) ? candidate : undefined;
}

function* walkStrings(value: unknown): Generator<string> {
  if (typeof value === "string") yield value;
  else if (Array.isArray(value)) for (const v of value) yield* walkStrings(v);
  else if (typeof value === "object" && value !== null) for (const v of Object.values(value)) yield* walkStrings(v);
}

/**
 * Placeholder tokens that are genuinely placeholders: a line carrying only the token (after list
 * and emphasis markup), or a manifest value that is only the token. A TODO inside prose is content;
 * rejecting it teaches the producer to censor honest narrative.
 */
export function placeholderTokens(data: Manifest, text: string): Set<string> {
  const found = new Set<string>();
  for (const line of text.split(/\r?\n/)) {
    if (asToken(stripChars(line.replace(LIST_PREFIX, "").trim(), "*_`#").trim())) {
      const upper = line.toUpperCase();
      for (const token of PLACEHOLDER_TOKENS) if (upper.includes(token)) found.add(token);
    }
  }
  for (const value of walkStrings(data)) {
    const token = asToken(value);
    if (token) found.add(token);
  }
  return found;
}

export function validateStructure(data: Manifest, text: string): string[] {
  const errors = containerErrors(data);
  if (errors.length) return errors;
  for (const key of REQUIRED) if (!(key in data)) errors.push(`missing field: ${key}`);
  for (const key of ["packet_id", "created_at", "objective"]) {
    if (key in data && !nonempty(data[key])) errors.push(`empty field: ${key}`);
  }
  if (data.packet_version !== "1") errors.push("packet_version must equal 1");
  const created = String(data.created_at ?? "");
  if (!ISO_8601.test(created) || Number.isNaN(Date.parse(created))) errors.push("created_at must be ISO-8601");
  const repo = obj(data.repository);
  for (const key of ["root", "branch", "head", "status_porcelain"]) {
    if (!(key in repo)) errors.push(`missing repository field: ${key}`);
  }
  if ("tree_digest" in repo && (typeof repo.tree_digest !== "string" || !TREE_DIGEST.test(repo.tree_digest))) {
    errors.push("repository.tree_digest must be `v1:` and 64 hex digits");
  }
  const nextAction = obj(data.next_action);
  for (const key of ["task", "purpose"]) {
    if (!nonempty(nextAction[key])) errors.push(`empty next_action field: ${key}`);
  }
  const skills = obj(data.skills_dispatched);
  if (skills.source !== "telemetry" && skills.source !== "model-reported") {
    errors.push("skills_dispatched.source must be telemetry or model-reported");
  }
  if (!Array.isArray(skills.items)) errors.push("skills_dispatched.items must be an array");
  list(data.tests).forEach((raw, i) => {
    const test = obj(raw);
    for (const key of ["command", "exit_code", "observed_at", "head"]) {
      if (!(key in test)) errors.push(`tests[${i}] lacks ${key}`);
    }
    if (!Number.isInteger(test.exit_code)) errors.push(`tests[${i}].exit_code must be an integer`);
  });
  list(data.claims).forEach((raw, i) => {
    const claim = obj(raw);
    const status = claim.status;
    if (status !== "verified" && status !== "unverified") errors.push(`claims[${i}].status is invalid`);
    if (!nonempty(claim.id) || !nonempty(claim.text)) errors.push(`claims[${i}] lacks id or text`);
    if (status === "verified") {
      const probe = obj(claim.probe);
      if (typeof probe.kind !== "string" || !["path", "commit", "command"].includes(probe.kind) ||
        typeof probe.value !== "string" || !nonempty(probe.value)) {
        errors.push(`claims[${i}] lacks a typed probe`);
      }
      if (!nonempty(claim.evidence)) errors.push(`claims[${i}] lacks evidence`);
    }
    if (status === "unverified" && !nonempty(claim.evidence)) errors.push(`claims[${i}] lacks a source in evidence`);
  });
  errors.push(...validateParked(data));
  if (text.includes(SCAFFOLD_MARKER)) errors.push(`unfinished marker present: ${SCAFFOLD_MARKER}`);
  for (const token of [...placeholderTokens(data, text)].sort()) errors.push(`unfinished marker present: ${token}`);
  for (const pattern of SECRET_PATTERNS) if (pattern.test(text)) errors.push("possible secret detected");
  for (const section of SECTIONS) if (!text.includes(section)) errors.push(`missing narrative section: ${section}`);
  return errors;
}

/**
 * Refuse a manifest whose own tests[] records a red receiver check. The producer refuses before
 * writing; this is the second line, for a packet written by another caller or edited by hand.
 */
export function validateRecordedChecks(data: Manifest): string[] {
  const errors: string[] = [];
  list(data.tests).forEach((raw, i) => {
    const test = obj(raw);
    const code = test.exit_code;
    if (Number.isInteger(code) && code !== 0) {
      errors.push(
        `recorded receiver check failed: tests[${i}] exited ${code}: ${test.command}. ` +
          "Fix the cause and produce the packet again.",
      );
    }
  });
  return errors;
}

export interface ReceiverCheck {
  name: string;
  command: string;
}

// Signals through stdout and always exits zero, so it cannot fail. Name the known instance.
const UNFAILABLE_CHECK = /^\s*git\s+status(\s+--porcelain(=\S+)?)*\s*$/;

export function lintReceiverChecks(checks: readonly ReceiverCheck[]): string[] {
  return checks
    .filter((check) => UNFAILABLE_CHECK.test(check.command))
    .map(
      (check) =>
        `receiver check '${check.name}' always exits zero, so it cannot fail and gates nothing: ${check.command}`,
    );
}
