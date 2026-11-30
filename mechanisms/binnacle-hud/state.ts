// The HUD's state is a fold over its own session entries (pi.appendEntry), which never enter the
// model's context. Pi's docs say to rebuild from the branch alone (1.7.0). The Log, the notes and
// the latest Memory decision use every entry, so a /tree jump loses no thought and undoes no
// withdrawal.
import type { Tag } from "./observer";

export const TYPE = "binnacle-hud";
export const LOG_MAX = 100;
export const MEMORY_MAX = 20;
export const TEXT_MAX = 2_000; // characters in one thought or Memory line
export const NOTES_MAX = 50;

export type Thought = { text: string; at: number };
export type Approved = { lines: string[]; at: number };
/** How a note reached the agent, or that it did not. */
export type How = "for you only" | "steered into the run" | "waits for your next message" | "sent with your message" | "you sent it";
export type Mark = "known" | "dismissed" | "read" | "wrong" | "useful";
export type Note = { key: string; tag: Tag; line: string; details: string; evidence?: string; agentKnows: boolean; at: number; how: How; mark?: Mark; version?: string; stakes?: string; decision?: string };
/** Marks that take a note off the panel. */
export const CLOSED: ReadonlySet<Mark | undefined> = new Set(["known", "dismissed", "wrong", "useful"]);

export type Rec =
  | { k: "thought"; text: string; at: number }
  | { k: "forget"; at: number }
  | { k: "draft"; lines: string[] }
  | { k: "approve"; lines: string[]; at: number }
  | { k: "delivered"; at: number; since: number }
  | { k: "note"; note: Note }
  | { k: "how"; key: string; how: How }
  | { k: "mark"; key: string; mark: Mark }
  | { k: "reviewed"; upTo: string }
  /** A drafted note the later turns had already settled: kept for the record, never shown. */
  | { k: "stale"; line: string; why: string; version: string };

/**
 * none: no session file exists, so decisions are only in this window. read: the latest decision was
 * read from the file, which does not prove that it survives a crash. unknown: neither is certain.
 */
export type Saved = "none" | "read" | "unknown";

export type State = {
  log: Thought[];
  draft: string[];
  approved: Approved | null;
  saved: Saved;
  /** The decision that a prepared request last applied (its `at`), and when one first did. */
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
      || (d.k === "approve" && strings(d.lines) && typeof d.at === "number")
      || (d.k === "delivered" && typeof d.at === "number" && typeof d.since === "number")
      || (d.k === "note" && isRecord(d.note) && typeof d.note.key === "string" && typeof d.note.line === "string")
      || ((d.k === "how" || d.k === "mark") && typeof d.key === "string")
      || (d.k === "reviewed" && typeof d.upTo === "string")
      || (d.k === "stale" && typeof d.line === "string");
    if (ok) out.push(d as Rec);
  }
  return out;
}

export function fold(all: readonly EntryLike[], branch: readonly EntryLike[]): State {
  const s: State = { log: [], draft: [], approved: null, saved: "none", delivered: null, notes: [], reviewedUpTo: null };
  for (const r of records(all)) {
    if (r.k === "thought") s.log = [...s.log, { text: r.text, at: r.at }].slice(-LOG_MAX);
    else if (r.k === "forget") s.log = s.log.filter((t) => t.at !== r.at);
    else if (r.k === "note") s.notes = [...s.notes.filter((n) => n.key !== r.note.key), r.note].slice(-NOTES_MAX);
    else if (r.k === "how") s.notes = s.notes.map((n) => (n.key === r.key ? { ...n, how: r.how } : n));
    else if (r.k === "mark") s.notes = s.notes.map((n) => (n.key === r.key ? { ...n, mark: r.mark } : n));
    else if (r.k === "reviewed") s.reviewedUpTo = r.upTo;
    else if (r.k === "approve") s.approved = { lines: r.lines.slice(0, MEMORY_MAX), at: r.at };
  }
  for (const r of records(branch)) {
    if (r.k === "draft") s.draft = r.lines.slice(0, MEMORY_MAX);
    else if (r.k === "delivered") s.delivered = { at: r.at, since: r.since };
  }
  return s;
}

export const clip = (text: string) => Array.from(text.trim()).slice(0, TEXT_MAX).join("");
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
 * The Memory status, for the panel (`text`) and the line above the editor (`strip`). A receipt shows
 * that the HUD prepared a request. It does not show that a provider received it. No receipt here
 * does not show that there was no request: it can be on another branch, in another window or unsaved.
 */
export function statusOf(s: Pick<State, "draft" | "approved" | "delivered" | "saved">): { text: string; strip: string; tone: Tone; send: boolean } {
  const snap = s.approved;
  const send = s.draft.length > 0;
  if (s.saved === "unknown") return { text: "Left out of requests. The latest decision could not be confirmed.", strip: "Memory left out", tone: "warning", send };
  if (!snap) return { text: send ? "Not sent." : "Empty.", strip: send ? "Memory not sent" : "", tone: null, send };
  const added = s.delivered?.at === snap.at ? hhmm(s.delivered.since) : "";
  const unsaved = s.saved === "none" ? " Not saved to a file." : "";
  if (!snap.lines.length) {
    return added
      ? { text: `Withdrawn. Left out of a request prepared at ${added}.${unsaved}`, strip: send ? "Memory withdrawn" : "", tone: null, send }
      : { text: `Withdrawn. No request without the lines is recorded here.${unsaved}`, strip: "Memory withdrawn", tone: null, send };
  }
  if (!same(s.draft, snap.lines)) {
    const version = `${hhmm(snap.at)} version`;
    return { text: `Changed since Send. ${added ? `The ${version} was added to a request at ${added}` : `No request with the ${version} is recorded here`}.${unsaved}`, strip: "Memory draft changed", tone: "accent", send: true };
  }
  return added
    ? { text: `Added to a request prepared at ${added}.${unsaved}`, strip: "Memory added to a request", tone: "success", send: false }
    : { text: `Approved at ${hhmm(snap.at)}. No request with these lines is recorded here.${unsaved}`, strip: "Memory approved", tone: null, send: false };
}
