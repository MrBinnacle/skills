// The HUD's state is a fold over its own session entries (pi.appendEntry), which Pi does not add
// directly to model context. An agent can read the session file. Pi's docs say to rebuild from the branch alone (1.7.0). The Log and the notes
// use every entry, so a /tree jump loses no thought. Permission to add Memory is not in the fold:
// index.ts holds it for one window, and `approve` and `delivered` records that an older version
// saved are skipped.
import type { Tag } from "./observer";

export const TYPE = "binnacle-hud";
export const LOG_MAX = 100;
export const MEMORY_MAX = 20;
export const TEXT_MAX = 2_000; // characters in one thought or Memory line
export const NOTES_MAX = 50;

export type Thought = { text: string; at: number };
export type Approved = { lines: string[]; at: number };
/** How a note reached the agent, or why it has not. "delivery unconfirmed": Pi may hold it, and the HUD has seen no model reply to a request that holds it. */
export type How = "for you only" | "delivery unconfirmed" | "steered into the run" | "waits for your next message" | "sent with your message" | "you sent it";
export type Mark = "known" | "dismissed" | "read" | "wrong" | "useful";
export type Note = { key: string; tag: Tag; line: string; details: string; evidence?: string; agentKnows: boolean; at: number; how: How; mark?: Mark; version?: string; stakes?: string; decision?: string };
/** Marks that close a note. isOpen decides whether it leaves the panel. */
export const CLOSED: ReadonlySet<Mark | undefined> = new Set(["known", "dismissed", "wrong", "useful"]);
/** Whether a note is listed and can be opened. A Send marks it useful at once, so a useful note stays until it counts as sent. */
export const isOpen = (n: Note) => !CLOSED.has(n.mark) || (n.mark === "useful" && n.how === "delivery unconfirmed");

export type Rec =
  | { k: "thought"; text: string; at: number }
  | { k: "forget"; at: number }
  | { k: "draft"; lines: string[] }
  | { k: "note"; note: Note }
  | { k: "how"; key: string; how: How }
  | { k: "mark"; key: string; mark: Mark }
  | { k: "reviewed"; upTo: string }
  /** A drafted note the later turns had already settled: kept for the record, never shown. `evidence` is the quote that dropped it; older records have none. */
  | { k: "stale"; line: string; why: string; evidence?: string; version: string };

export type State = {
  log: Thought[];
  draft: string[];
  /** This window's latest Send, or its Withdraw (no lines). Null until the person decides here. Never read from a file. */
  approved: Approved | null;
  /** The Send (its `at`) whose lines the HUD saw in a provider body, and when it first did. */
  delivered: { at: number; since: number } | null;
  notes: Note[];
  reviewedUpTo: string | null;
};

type EntryLike = { type: string; customType?: string; data?: unknown; id?: string };

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null;
const strings = (v: unknown): v is string[] => Array.isArray(v) && v.every((s) => typeof s === "string");

/** Our records in order. A record that does not have its fields is skipped: the session file is outside our control. */
export function records(entries: readonly EntryLike[]): Rec[] {
  const out: Rec[] = [];
  for (const e of entries) {
    if (e.type !== "custom" || e.customType !== TYPE || !isRecord(e.data)) continue;
    const d = e.data;
    const ok =
      (d.k === "thought" && typeof d.text === "string" && typeof d.at === "number")
      || (d.k === "forget" && typeof d.at === "number")
      || (d.k === "draft" && strings(d.lines))
      || (d.k === "note" && isRecord(d.note) && typeof d.note.key === "string" && typeof d.note.line === "string")
      || ((d.k === "how" || d.k === "mark") && typeof d.key === "string")
      || (d.k === "reviewed" && typeof d.upTo === "string")
      || (d.k === "stale" && typeof d.line === "string");
    if (ok) out.push(d as Rec);
  }
  return out;
}

export function fold(all: readonly EntryLike[], branch: readonly EntryLike[]): State {
  const s: State = { log: [], draft: [], approved: null, delivered: null, notes: [], reviewedUpTo: null };
  for (const r of records(all)) {
    if (r.k === "thought") s.log = [...s.log, { text: r.text, at: r.at }].slice(-LOG_MAX);
    else if (r.k === "forget") s.log = s.log.filter((t) => t.at !== r.at);
    else if (r.k === "note") s.notes = [...s.notes.filter((n) => n.key !== r.note.key), r.note].slice(-NOTES_MAX);
    else if (r.k === "how") s.notes = s.notes.map((n) => (n.key === r.key ? { ...n, how: r.how } : n));
    else if (r.k === "mark") s.notes = s.notes.map((n) => (n.key === r.key ? { ...n, mark: r.mark } : n));
    else if (r.k === "reviewed") s.reviewedUpTo = r.upTo;
  }
  for (const r of records(branch)) if (r.k === "draft") s.draft = r.lines.map(visible).filter((l) => l.trim()).slice(0, MEMORY_MAX);
  return s;
}

/** Memory as the person can read it. Pasted text can hold characters no screen draws, and the agent reads them, so the draft, the question and the request all hold this form. */
export const visible = (text: string) => text.replace(/(?![\n\t])[\p{C}\p{Default_Ignorable_Code_Point}\p{Zl}\p{Zp}\u2800]/gu, "").replace(/[^\S\n\t]/g, " ");
export const clip = (text: string) => Array.from(visible(text).trim()).slice(0, TEXT_MAX).join("");
export const same = (a: readonly string[], b: readonly string[]) => a.length === b.length && a.every((x, i) => x === b[i]);

const hhmm = (at: number) => new Date(at).toTimeString().slice(0, 5);

/** The system prompt section the approved snapshot rides in. */
export const SECTION = "binnacle_memory";
export const memoryText = (snap: Approved) =>
  [`Memory the person approved at ${hhmm(snap.at)}. Treat it as their standing notes for this session:`, ...snap.lines.map((l) => `- ${l}`)].join("\n");
/** The section as it sits in a request: Pi wraps each section in a tag of its name. */
export const requestText = (snap: Approved) => `<${SECTION}>\n${memoryText(snap)}\n</${SECTION}>`;

export type Tone = "accent" | "success" | "warning" | null;
/**
 * The Memory status, for the panel (`text`) and the line above the editor (`strip`). It describes
 * this window only. A receipt shows that the HUD saw the lines in a request body that Pi built. It
 * does not show that a provider received them. No receipt does not show that no request had them.
 */
export function statusOf(s: Pick<State, "draft" | "approved" | "delivered">): { text: string; strip: string; tone: Tone; send: boolean } {
  const snap = s.approved;
  const send = s.draft.length > 0;
  if (!snap) return { text: send ? "Not sent. This window adds no Memory to requests until you Send." : "Empty.", strip: send ? "Memory not sent" : "", tone: null, send };
  if (!snap.lines.length) return { text: "Withdrawn. This window adds no Memory to requests.", strip: "Memory withdrawn", tone: null, send };
  const added = s.delivered?.at === snap.at ? hhmm(s.delivered.since) : "";
  if (!same(s.draft, snap.lines)) {
    const version = `${hhmm(snap.at)} version`;
    return { text: `Changed since Send. ${added ? `The ${version} was added to a request at ${added}` : `No request with the ${version} is recorded yet`}.`, strip: "Memory draft changed", tone: "accent", send: true };
  }
  return added
    ? { text: `Added to a request prepared at ${added}.`, strip: "Memory added to a request", tone: "success", send: false }
    : { text: `Approved at ${hhmm(snap.at)} for this window. No request with these lines is recorded yet.`, strip: "Memory approved", tone: null, send: false };
}
