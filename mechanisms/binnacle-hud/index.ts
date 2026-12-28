import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { randomUUID } from "node:crypto";
import { lstatSync, mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { agentDir } from "../shared/agent-dir";
import { grounded, newest, recordOf, OUTPUT_TOKENS, parseRecheck, parseReply, PROMPT_VERSION, quoted, RECHECK, recheckMessage, repeats, serialize, settles, SYSTEM, TRANSCRIPT_CHARS, userMessage, Watch, type Msg } from "./observer";
import { type Kit, openNotes, Panel, Question } from "./panel";
import { type Approved, CLOSED, clip, fold, type How, isOpen, type Mark, MEMORY_MAX, memoryText, type Note, type Rec, requestText, SECTION, same, type State, statusOf, TYPE } from "./state";

/** off: no looks. panel: notes stay with the person. forward: notes also reach the agent. */
export type Mode = "off" | "panel" | "forward";
const MODES: readonly Mode[] = ["off", "panel", "forward"];
// panel until the prompt measures >=50% worth-it and <=10% not-true on delivered notes (README).
export const DEFAULT_MODE: Mode = "panel";
/** A strip headline clears after this many of the person's prompts, read or not. */
export const STRIP_PROMPTS = 2;
/** Rereads of later turns before a note is shown; see stillHolds. */
export const RECHECKS_MAX = 3;

// One setting for every session (HAX guideline 17, global controls), beside Pi's own settings.
// Undefined when Pi's settings folder is given as a path that depends on where Pi runs.
export const settingsPath = () => {
  const dir = agentDir();
  return dir && join(dir, "binnacle-hud.json");
};
const NO_FOLDER = "PI_CODING_AGENT_DIR is not a full path, so a project could supply this setting. Set it to a full path and restart Pi.";
/** The saved setting. No file gives `unsaved`: the default at a session's start, as on a new install. A file that is there but holds no setting this
 *  version knows may have said off, so it is undefined: the caller makes no paid call and says so. */
export function readMode(path = settingsPath(), unsaved: Mode = DEFAULT_MODE): Mode | undefined {
  if (!path) return undefined;
  try {
    if (!lstatSync(path, { throwIfNoEntry: false })) return unsaved;
    const v = (JSON.parse(readFileSync(path, "utf-8")) as { observer?: unknown }).observer;
    return MODES.find((m) => m === v);
  } catch {
    return undefined;
  }
}
function writeMode(mode: Mode, path = settingsPath()) {
  if (!path) throw new Error(NO_FOLDER);
  mkdirSync(dirname(path), { recursive: true });
  const temp = `${path}.${randomUUID()}.tmp`;
  try {
    writeFileSync(temp, JSON.stringify({ observer: mode }) + "\n", { mode: 0o600 });
    renameSync(temp, path);
  } finally {
    rmSync(temp, { force: true });
  }
}

/**
 * Binnacle HUD for Pi: a Log of thoughts kept beside the session, a Memory the person approves
 * into the agent's system prompt, and an observer that reads the session every few turns and
 * raises what the person should know. The HUD does not insert the Log into requests; it adds
 * approved Memory and forwards notes only under its own routing rules. Pi's session file is not private.
 */
export default function (pi: ExtensionAPI) {
  let ctx: ExtensionContext | undefined;
  let state: State = fold([], []);
  let kit: Kit | undefined;
  let panel: { done: () => void } | undefined;
  let watch = new Watch();
  let looking: AbortController | undefined;
  let mode: Mode = DEFAULT_MODE;
  let branchEpoch = 0;
  let menuEpoch: number | undefined;
  let confirming: symbol | undefined;
  const dialogs = new Set<symbol>();
  // The person's latest Send or Withdraw, held only here: in this window, for the session it was made
  // in. No file holds it, so nothing read from a file can bring withdrawn Memory back.
  let permit: { approved: Approved; delivered: State["delivered"]; session: string } | undefined;
  let prompts: number[] = []; // when the person sent each prompt this session

  const refold = () => {
    if (!ctx) return;
    state = fold(ctx.sessionManager.getEntries(), ctx.sessionManager.getBranch());
    if (permit?.session === ctx.sessionManager.getSessionId()) Object.assign(state, { approved: permit.approved, delivered: permit.delivered });
    paint();
  };
  const add = (rec: Rec) => {
    pi.appendEntry(TYPE, rec);
    refold();
  };

  // --- surfaces -------------------------------------------------------------------------------
  function paint() {
    if (!ctx?.hasUI) return;
    const t = ctx.ui.theme;
    const fresh = state.notes.filter((n) => !n.mark && prompts.filter((p) => p > n.at).length < STRIP_PROMPTS).at(-1);
    const parts: string[] = [];
    const memory = statusOf(state).strip;
    if (memory) parts.push(memory);
    const open = state.notes.filter(isOpen).length;
    if (open) parts.push(`${open} heads-up${open === 1 ? "" : "s"}`);
    if (state.log.length) parts.push(`${state.log.length} kept`);
    const line = fresh
      ? `${t.fg("warning", "◆")} ${t.bold(fresh.tag === "heads-up" ? "Heads up" : "Worth knowing")} ${t.fg("dim", "·")} ${fresh.line} ${t.fg("dim", "· alt+h")}`
      : parts.length
        ? `${t.fg("accent", "◆")} ${t.fg("dim", `Binnacle · ${parts.join(" · ")} · alt+h`)}`
        : t.fg("dim", "Binnacle · alt+h menu");
    ctx.ui.setWidget(TYPE, [line]);
  }

  async function loadKit(): Promise<Kit | undefined> {
    if (kit) return kit;
    try {
      kit = (await import("@earendil-works/pi-tui")) as unknown as Kit;
    } catch {
      kit = undefined;
    }
    return kit;
  }

  // The panel is drawn over Pi's dialogs, so it hides while one of the HUD's is open: nobody
  // should approve Memory they cannot read. Pi's ui_prompt events cannot say when, because the
  // open panel counts as a prompt itself.
  async function dialog<T>(ask: () => Promise<T>): Promise<T> {
    const id = Symbol();
    dialogs.add(id);
    try {
      return await ask();
    } finally {
      dialogs.delete(id);
    }
  }

  // The panel only displays; it never takes the keys, so the prompt stays the one place to type.
  async function show(c: ExtensionContext) {
    if (panel || c.mode !== "tui") return;
    const epoch = branchEpoch;
    const k = await loadKit();
    if (epoch !== branchEpoch) return;
    if (!k) return c.ui.notify("Binnacle: the TUI kit did not load.", "error");
    void c.ui.custom<void>(
      (_tui, theme, _keys, done) => {
        panel = { done: () => done() };
        return Object.assign(new Panel(k, theme, () => state, () => mode === "off" ? "observer off" : mode === "panel" ? "panel only" : "forwarding enabled"), { dispose: () => (panel = undefined) });
      },
      {
        overlay: true,
        overlayOptions: () => {
          const cols = process.stdout.columns ?? 120;
          const visible = () => !dialogs.size;
          return cols >= 110
            ? { visible, anchor: "top-right", width: "36%", minWidth: 40, maxHeight: "85%", margin: { top: 1, right: 1 }, nonCapturing: true }
            : { visible, anchor: "top-center", width: "94%", maxHeight: "70%", margin: { top: 1 }, nonCapturing: true };
        },
      },
    ).finally(() => (panel = undefined));
  }

  // --- alt+h: one menu for every action -----------------------------------------------------
  const SEND = "Send to the agent now";
  const COPY = "Copy to the clipboard";
  const NOTE_MARKS: Array<[string, Mark]> = [["Useful: worth receiving", "useful"], ["I knew this", "known"], ["Wrong", "wrong"], ["Dismiss", "dismissed"]];
  const SENT: ReadonlySet<How> = new Set(["steered into the run", "sent with your message", "you sent it"]);
  // Pi may still hold an unconfirmed note, so another Send could put it in a request twice.
  const canSend = (how: How) => !SENT.has(how) && how !== "delivery unconfirmed";

  async function menu(c: ExtensionContext) {
    if (!c.hasUI || menuEpoch === branchEpoch) return;
    const epoch = (menuEpoch = branchEpoch);
    try {
      await dialog(() => chooseAction(c, epoch));
    } finally {
      if (menuEpoch === epoch) menuEpoch = undefined;
    }
  }

  async function chooseAction(c: ExtensionContext, epoch: number) {
    await show(c);
    if (epoch !== branchEpoch) return;
    const notes = openNotes(state);
    const rows = new Map<string, () => Promise<unknown> | unknown>();
    notes.forEach((n, i) => rows.set(`${i + 1}. ${n.line}`, () => noteMenu(c, n)));
    rows.set("Keep a thought in the Log", () => logPrompt(c));
    if (state.log.length) rows.set("Review Log and draft Memory", async () => {
      if (state.draft.length >= MEMORY_MAX) return c.ui.notify(`Memory keeps at most ${MEMORY_MAX} lines.`, "warning");
      const recent = [...state.log].reverse();
      const options = recent.map((item, i) => `${i + 1}. ${item.text}`);
      const pick = await c.ui.select("Choose a thought to edit into Memory", options);
      if (!pick || epoch !== branchEpoch) return;
      const selected = recent[options.indexOf(pick)];
      if (!selected) return;
      const text = clip((await c.ui.editor("Edit Memory draft · original thought stays in Log", selected.text)) ?? "");
      if (!text || epoch !== branchEpoch) return;
      if (state.draft.length >= MEMORY_MAX) return c.ui.notify("Memory filled while you were editing. Nothing added.", "warning");
      add({ k: "draft", lines: [...state.draft, text] });
      c.ui.notify("Added to the Memory draft. Send to approve.", "info");
    });
    if (state.approved?.lines.length) rows.set("Withdraw approved Memory", () => sendMemory(c, true));
    rows.set("Add a Memory line", async () => {
      if (state.draft.length >= MEMORY_MAX) return c.ui.notify(`Memory keeps at most ${MEMORY_MAX} lines.`, "warning");
      const text = clip((await c.ui.input("Add a Memory line", "a fact the agent should keep")) ?? "");
      if (!text || epoch !== branchEpoch) return;
      if (state.draft.length >= MEMORY_MAX) return c.ui.notify("Memory filled while you were typing. Nothing added.", "warning");
      add({ k: "draft", lines: [...state.draft, text] });
    });
    if (state.draft.length && statusOf(state).send) rows.set("Send Memory to the agent", () => sendMemory(c));
    if (state.draft.length) rows.set("Remove a Memory line", async () => {
      const lines = [...state.draft];
      const options = lines.map((line, i) => `${i + 1}. ${line}`);
      const pick = await c.ui.select("Remove which Memory line?", options);
      if (pick === undefined || epoch !== branchEpoch) return;
      if (!same(lines, state.draft)) return c.ui.notify("Memory changed. Choose the line again.", "warning");
      const index = options.indexOf(pick);
      if (index >= 0) add({ k: "draft", lines: lines.filter((_, i) => i !== index) });
    });
    if (state.log.length) rows.set("Forget a thought", async () => {
      const recent = [...state.log].reverse();
      const options = recent.map((t, i) => `${i + 1}. ${t.text}`);
      const pick = await c.ui.select("Forget which thought?", options);
      const hit = pick === undefined ? undefined : recent[options.indexOf(pick)];
      if (hit && epoch === branchEpoch) add({ k: "forget", at: hit.at });
    });
    rows.set("Hide the panel", () => panel?.done());
    const title = notes.length ? `Binnacle · ${notes.length} heads-up${notes.length === 1 ? "" : "s"}` : "Binnacle · no heads-ups";
    const pick = await c.ui.select(title, [...rows.keys()]);
    if (epoch === branchEpoch && pick !== undefined) await rows.get(pick)?.();
  }

  async function noteMenu(c: ExtensionContext, n: Note) {
    const epoch = branchEpoch;
    const current = () => state.notes.find(note => note.key === n.key);
    const opened = current();
    if (!opened || !isOpen(opened)) return;
    n = opened;
    try {
      if (!n.mark) markNote(n.key, "read");
    } catch {
      // The menu still opens, so Copy stays in reach.
    }
    const head = [n.line, n.stakes && `Why it matters: ${n.stakes}`, n.decision && `Your call: ${n.decision}`].filter(Boolean);
    const body = [...head, "", n.details, n.evidence ? `\nFrom the record: “${n.evidence}”` : "", `\n${n.how === "for you only" ? "Not forwarded by the HUD; saved in the session" : n.how}`].join("\n");
    // Copy comes first: Enter makes the first choice even when the window is too short to show it.
    const options = [COPY, ...(canSend(n.how) ? [SEND] : []), ...NOTE_MARKS.filter(([, mark]) => mark !== n.mark).map(([label]) => label)];
    const pick = await c.ui.select(body, options);
    if (epoch !== branchEpoch) return;
    const latest = current();
    if (!latest || !isOpen(latest)) {
      if (pick !== undefined) c.ui.notify("This note left the list while its menu was open, so your choice was not applied.", "info");
      return;
    }
    if (pick === SEND) {
      if (!canSend(latest.how)) return c.ui.notify(`This note was already given to Pi: ${latest.how}.`, "info");
      // Steer a busy agent before its next model call; start a turn on an idle one. The status is
      // saved first: if Pi got the note and the save failed, the menu would offer Send again.
      try {
        add({ k: "how", key: n.key, how: "delivery unconfirmed" });
      } catch {
        return c.ui.notify("Could not send the heads-up. It remains in the panel.", "error");
      }
      try {
        pi.sendMessage({ customType: TYPE, content: quoted(n), display: true, details: { key: n.key, how: "you sent it" } }, { deliverAs: "steer", triggerTurn: true });
      } catch {
        c.ui.notify("Could not send the heads-up. It remains in the panel.", "error");
        try {
          add({ k: "how", key: n.key, how: latest.how });
        } catch {
          // It stays unconfirmed, with Copy and no Send.
        }
        return;
      }
      markNote(n.key, "useful"); // sending it says it was worth receiving
    } else if (pick === COPY) {
      const text = [n.line, "", n.details, n.evidence ? `\nFrom the record: "${n.evidence}"` : ""].join("\n").trim();
      try {
        const { copyToClipboard } = await import("@earendil-works/pi-coding-agent");
        await copyToClipboard(text);
        c.ui.notify("Heads-up copied.", "info");
      } catch {
        c.ui.notify("Could not reach the clipboard.", "error");
      }
    } else {
      const mark = NOTE_MARKS.find(([label]) => label === pick)?.[1];
      if (mark) markNote(n.key, mark);
    }
  }

  async function logPrompt(c: ExtensionContext) {
    const epoch = branchEpoch;
    const text = await dialog(() => c.ui.input("Keep a thought in the Log", "Saved in the session; the agent can read the file"));
    if (epoch === branchEpoch && text && keep(text)) c.ui.notify("Kept in the Log.", "info");
  }

  // Undefined when Pi's dialog cannot be loaded.
  async function loadDialog() {
    try {
      return (await import("@earendil-works/pi-coding-agent")).ExtensionSelectorComponent;
    } catch {
      return undefined;
    }
  }

  async function sendMemory(c: ExtensionContext, withdraw = false) {
    refold();
    const approved = state.approved?.lines ?? [];
    if (withdraw && !approved.length) return c.ui.notify("No Memory is approved in this window.", "info");
    if (!state.draft.length && !approved.length) return c.ui.notify("Memory is empty.", "info");
    if (!c.hasUI || confirming) return;
    const lines = withdraw ? [] : [...state.draft];
    const session = c.sessionManager.getSessionId();
    const ticket = (confirming = Symbol());
    try {
      const title = lines.length ? "Send Memory" : "Withdraw Memory";
      const question = lines.length
        ? `Give these lines to the agent’s instructions?\n\n${lines.map(l => `- ${l}`).join("\n")}`
        : `Stop adding approved Memory to this window's requests? Your draft stays.\n\n${state.approved?.lines.join("\n") ?? ""}`;
      const n = state.approved?.lines.length;
      const short = lines.length
        ? "Not sent. This window is too short to show every line. Make it taller, or close this and shorten the draft."
        : `Stop adding approved Memory${n ? ` (${n} ${n === 1 ? "line" : "lines"})` : ""} to this window's requests? Your draft stays.`;
      const tui = c.mode === "tui";
      const Dialog = tui ? await loadDialog() : undefined;
      if (confirming !== ticket) return;
      if (tui && !Dialog && lines.length) return c.ui.notify("Not sent. Pi's dialog did not load.", "error");
      const yes = await dialog(() => Dialog
        ? c.ui.custom<boolean>((host, _theme, _keys, done) => {
          const view = (text: string, options: string[]) => new Dialog(`${title}\n${text}`, options, (o) => done(o === "Yes"), () => done(false));
          return new Question(host.terminal, view(question, ["Yes", "No"]), view(short, lines.length ? ["Close"] : ["Yes", "No"]));
        }, { overlay: true, overlayOptions: { anchor: "bottom-center", width: "100%" }, blocked: { kind: "permission", message: title } })
        : c.ui.confirm(title, tui ? short : question));
      if (!yes || confirming !== ticket) return;
      permit = { approved: { lines, at: Date.now() }, delivered: null, session };
      refold();
      c.ui.notify(lines.length
        ? "Approved for this window. The next request Pi prepares can include these lines. After a reload, or in a reopened or copied session or another window, the HUD adds no Memory until you Send again."
        : "Withdrawn. This window adds no Memory to requests. Your draft stays.", "info");
    } finally {
      if (confirming === ticket) confirming = undefined;
    }
  }

  // --- Log and Memory -------------------------------------------------------------------------
  function keep(text: string) {
    const t = clip(text);
    if (!t) return false;
    add({ k: "thought", text: t, at: Math.max(Date.now(), (state.log.at(-1)?.at ?? 0) + 1) });
    return true;
  }

  function markNote(key: string, mark: Mark) {
    add({ k: "mark", key, mark });
    if (mark === "dismissed" || mark === "wrong") watch.dismissed();
    if (mark === "read" || mark === "useful") watch.valued();
  }

  // --- the observer ---------------------------------------------------------------------------
  type EntryLike = { id: string; type: string; message?: Msg; summary?: string; customType?: string; content?: unknown; targetId?: string; replacement?: { content: unknown } | null };

  /** Reads entries as Pi's agent does: the branch's latest context_edit hides an entry (null) or replaces its content. */
  function msgs(es: readonly EntryLike[], branch: readonly EntryLike[]): Msg[] {
    const edits = new Map(branch.filter((e) => e.type === "context_edit").map((e) => [e.targetId, e.replacement]));
    return es.flatMap((e): Msg[] => {
      const m: Msg | undefined = e.type === "message" ? e.message
        : e.type === "custom_message" ? { role: "custom", customType: e.customType, content: e.content }
        : undefined;
      const replacement = edits.get(e.id);
      if (!m || replacement === null) return [];
      return [replacement ? { ...m, content: replacement.content } as Msg : m];
    });
  }

  function lookAt(branch: readonly EntryLike[]) {
    const from = state.reviewedUpTo ? branch.findIndex((e) => e.id === state.reviewedUpTo) + 1 : 0;
    const lastCompaction = branch.findLastIndex((e) => e.type === "compaction");
    const start = Math.max(from, lastCompaction + 1);
    const fresh = msgs(branch.slice(start), branch);
    const hasRequest = fresh.some((m) => m.role === "user");
    const before = hasRequest ? undefined : msgs(branch.slice(0, start), branch).findLast((m) => m.role === "user");
    return {
      request: before ? serialize([before], TYPE).replace(/^\[Person\]: /, "") : "",
      summary: lastCompaction >= 0 ? String(branch[lastCompaction]!.summary ?? "") : "",
      turns: newest(serialize(fresh, TYPE), TRANSCRIPT_CHARS),
      upTo: branch.at(-1)?.id,
    };
  }

  function setMode(next: Mode) {
    mode = next;
    // A note still waiting for a message stays with the person once forwarding stops.
    if (next !== "forward") for (const n of state.notes.filter((x) => x.how === "waits for your next message")) add({ k: "how", key: n.key, how: "for you only" });
  }
  /** The setting is shared by every open window, so read it again before each paid call and each forward. A file
   *  that has gone since says nothing new: the window keeps the mode it has, so off stays off. */
  function syncMode(c: ExtensionContext) {
    const saved = readMode(undefined, mode);
    if (!saved && mode !== "off") {
      const path = settingsPath();
      c.ui.notify(`Binnacle: the observer setting could not be read, so the observer is off. Nothing is sent for review. ${path ? `Set it again with /hud observer off, panel or forward. File: ${path}` : NO_FOLDER}`, "warning");
    }
    if ((saved ?? "off") !== mode) setMode(saved ?? "off");
  }

  async function review(c: ExtensionContext) {
    syncMode(c);
    if (looking || mode === "off" || !c.hasUI || !c.model) return;
    const branch = c.sessionManager.getBranch() as unknown as EntryLike[];
    const look = lookAt(branch);
    if (!look.upTo || !look.turns.trim()) return;
    watch.reviewed();
    const text = userMessage(look);
    const ac = (looking = new AbortController());
    try {
      const reply = await c.modelRegistry.complete(
        c.model,
        { systemPrompt: SYSTEM, messages: [{ role: "user", content: [{ type: "text", text }], timestamp: Date.now() }] },
        // One-off call: a cache write costs extra and is never read back.
        { signal: ac.signal, maxTokens: OUTPUT_TOKENS, cacheRetention: "none", sessionId: `${TYPE}-observer-${Date.now()}` },
      );
      if (ac.signal.aborted || reply.stopReason === "error" || reply.stopReason === "aborted") return;
      const said = reply.content.filter((b) => b.type === "text").map((b) => (b as { text: string }).text).join("\n");
      const r = parseReply(said);
      if (r.kind === "bad") return; // not a review: the cursor stays, so these turns are looked at again
      if (r.kind === "note" && grounded(r.evidence, recordOf(text)) && !repeats(r.line, state.notes.map(n => n.line))) {
        const holds = await stillHolds(c, r, look.upTo, ac.signal);
        if (ac.signal.aborted) return;
        if (holds) deliver(c, { key: randomUUID(), tag: r.tag, line: r.line, details: r.details, evidence: r.evidence, agentKnows: r.agentKnows, at: Date.now(), how: "for you only", version: PROMPT_VERSION, ...(r.stakes && { stakes: r.stakes }), ...(r.decision && { decision: r.decision }) });
      }
      add({ k: "reviewed", upTo: look.upTo });
    } catch {
      // A failed look shows nothing and moves no cursor; the next look reads these turns again.
    } finally {
      if (looking === ac) looking = undefined;
    }
  }

  // The statechart in the README: the agent keeps working while the observer answers, so turns
  // that arrived meanwhile are read before a note is shown, and again if more arrive during that
  // read. A note is recorded as stale and never shown only when the answer quotes the later turns it
  // was shown; any other answer keeps the note.
  async function stillHolds(c: ExtensionContext, note: { line: string; details: string; evidence: string }, readUpTo: string, signal: AbortSignal): Promise<boolean> {
    for (let pass = 0; pass < RECHECKS_MAX; pass++) {
      const branch = c.sessionManager.getBranch() as unknown as EntryLike[];
      const turns = serialize(msgs(branch.slice(branch.findIndex((e) => e.id === readUpTo) + 1), branch), TYPE);
      if (!turns.trim()) return true;
      syncMode(c);
      if (mode === "off") return true; // turned off in another window: no more paid calls, and the grounded note is still shown
      readUpTo = branch.at(-1)!.id;
      const later = newest(turns, TRANSCRIPT_CHARS);
      let v: ReturnType<typeof parseRecheck>;
      try {
        const reply = await c.modelRegistry.complete(
          c.model!,
          { systemPrompt: RECHECK, messages: [{ role: "user", content: [{ type: "text", text: recheckMessage(note, later) }], timestamp: Date.now() }] },
          { signal, maxTokens: OUTPUT_TOKENS, cacheRetention: "none", sessionId: `${TYPE}-recheck-${Date.now()}` },
        );
        if (signal.aborted) return false;
        if (reply.stopReason === "error" || reply.stopReason === "aborted") return true; // the note was grounded; a failed check keeps it
        v = parseRecheck(reply.content.filter((b) => b.type === "text").map((b) => (b as { text: string }).text).join("\n"));
      } catch {
        return true; // a check that throws keeps it too; review drops it if the look was cancelled
      }
      if (!v.holds && settles(v.evidence, note, later)) {
        add({ k: "stale", line: note.line, why: v.why, evidence: v.evidence, version: PROMPT_VERSION });
        return false;
      }
    }
    // shortcut: an agent still moving after RECHECKS_MAX rereads gets the note as last read; holding it until agent_end would close this.
    return true;
  }

  // A note the agent already stated is for the person only. Otherwise a busy agent gets it
  // before its next model call; an idle one gets it with the person's next message.
  function deliver(c: ExtensionContext, note: Note) {
    syncMode(c);
    const forward = !note.agentKnows && mode === "forward";
    const steer = forward && !c.isIdle();
    // Saved before Pi gets it, so a note Pi holds always has a record.
    add({ k: "note", note: { ...note, how: steer ? "delivery unconfirmed" : forward ? "waits for your next message" : "for you only" } });
    if (!steer) return;
    try {
      pi.sendMessage({ customType: TYPE, content: quoted(note), display: true, details: { key: note.key, how: "steered into the run" } }, { deliverAs: "steer" });
    } catch {
      add({ k: "how", key: note.key, how: "waits for your next message" });
    }
  }

  // A note given to Pi counts as sent only when a model replied to a request whose messages hold it
  // and whose body holds its text. An abort can stop a request at each step before the reply, and
  // Pi still builds some bodies after one. A failed or aborted reply confirms nothing: Esc can drop
  // a note, and an abort or a failed route can leave it for the next request (Pi 1.6.1, 1.7.0).
  let preparing: Array<{ key: string; how: How; inBody?: boolean }> = [];
  function prepare(messages: readonly unknown[]) {
    preparing = [];
    for (const m of messages as Array<{ role?: string; customType?: string; details?: { key?: unknown; keys?: unknown; how?: unknown } } | null>) {
      if (m?.role !== "custom" || m.customType !== TYPE) continue;
      const { key, keys, how } = m.details ?? {};
      for (const n of state.notes.filter((x) => x.key === key || (Array.isArray(keys) && keys.includes(x.key))))
        preparing.push({ key: n.key, how: SENT.has(how as How) ? (how as How) : "steered into the run" });
    }
  }
  const bodyHolds = (payload: unknown, text: string) => JSON.stringify(payload).includes(JSON.stringify(text).slice(1, -1));
  const unsent = (key: string) => state.notes.find((n) => n.key === key && !SENT.has(n.how));
  function inBody(payload: unknown) {
    for (const p of preparing) p.inBody = false;
    for (const p of preparing) {
      const n = unsent(p.key);
      p.inBody = !!n && bodyHolds(payload, quoted(n));
    }
  }
  // "pending" and "deferred" end a message before the model has answered.
  const ANSWERED = new Set(["stop", "length", "toolUse"]);
  function replied(stopReason: string) {
    const asked = preparing;
    preparing = []; // the next reply belongs to another request
    if (!ANSWERED.has(stopReason)) return;
    for (const { key, how, inBody } of asked) if (inBody && unsent(key)) add({ k: "how", key, how });
  }

  // --- events ---------------------------------------------------------------------------------
  function cancelReview() {
    looking?.abort();
    looking = undefined;
  }
  function leaveBranch() {
    branchEpoch++;
    confirming = undefined;
    dialogs.clear();
    cancelReview();
    watch = new Watch();
  }
  // Every way into a session ends the permission: a start, a reload, a reopened, copied, imported or
  // switched session. The draft is read back from the file. The permission is not.
  pi.on("session_start", async (_event, c) => {
    leaveBranch();
    ctx = c;
    prompts = [];
    permit = undefined;
    refold();
    mode = DEFAULT_MODE;
    syncMode(c);
    void loadKit();
  });
  pi.on("session_tree", async (_e, c) => {
    leaveBranch();
    ctx = c;
    refold();
  });
  pi.on("session_shutdown", async () => {
    leaveBranch();
    panel?.done();
    permit = undefined;
    ctx = undefined;
  });

  pi.on("before_agent_start", async (event, c) => {
    ctx = c;
    const sections = event.systemPromptOptions.sections ?? (event.systemPromptOptions.sections = {});
    delete sections[SECTION]; // Memory is added to each request, never to the prompt that Pi saves
    refold();
    if (event.messageType !== "user") return;
    prompts.push(Date.now());
    syncMode(c);
    paint();
    const waiting = mode === "forward" ? state.notes.filter((n) => n.how === "waits for your next message" && !CLOSED.has(n.mark)) : [];
    const given = waiting.filter((n) => {
      try {
        add({ k: "how", key: n.key, how: "delivery unconfirmed" });
        return true;
      } catch {
        return false; // it still waits, for the next message
      }
    });
    if (!given.length) return;
    return { message: { customType: TYPE, content: given.map(quoted).join("\n\n"), display: true, details: { keys: given.map((n) => n.key), how: "sent with your message" } } };
  });

  // Pi keeps each earlier value of a section, and models with supportsMidConvoSystemMessages are
  // sent them all (1.7.0), so every copy is removed first: one an older HUD version saved, or
  // another extension's. The removal runs before the guarded step, so an error there still
  // returns messages without Memory. A later handler can change what this one returns.
  pi.on("context_with_system", async (event, c) => {
    type Message = { role?: string; sections?: Record<string, string | null> };
    try {
      prepare(event.messages);
    } catch {
      // A note that was not read here keeps saying delivery unconfirmed.
    }
    let changed = false;
    const messages = (event.messages as Message[]).map((m) => {
      if (typeof m?.sections !== "object" || !m.sections || !(SECTION in m.sections)) return m;
      changed = true;
      const sections = { ...m.sections };
      delete sections[SECTION];
      return { ...m, sections };
    });
    try {
      const snap = permit?.session === c.sessionManager.getSessionId() ? permit.approved : undefined;
      const head = messages[0];
      if (snap?.lines.length && head?.role === "system" && head.sections && typeof head.sections === "object") {
        messages[0] = { ...head, sections: { ...head.sections, [SECTION]: requestText(snap) } };
        changed = true;
      }
    } catch {
      // The request goes out without Memory, and the status keeps saying that no request had it.
    }
    return changed ? { messages: messages as typeof event.messages } : undefined;
  });

  // Pi can replay a saved request after Memory approval changes. The decision event does not
  // identify the saved request.
  pi.on("cache_warming_decision", () => ({ action: "stop" }));

  // The last hook before the provider call sees the body Pi built. The Memory receipt records that
  // this body held the lines. It does not show that the provider received it. A note also needs
  // the reply to that request.
  // Pi runs this hook for the agent's requests, and when it resends the last one to keep its cache
  // warm. It does not run it for the observer's requests or a /compact summary (Pi 1.6.1, 1.7.0).
  pi.on("before_provider_request", async (event, c) => {
    try {
      inBody(event.payload);
    } catch {
      // This request confirms no note whose text was not checked.
    }
    try {
      if (!permit?.approved.lines.length || permit.delivered || permit.session !== c.sessionManager.getSessionId()) return;
      if (!bodyHolds(event.payload, memoryText(permit.approved))) return;
      permit.delivered = { at: permit.approved.at, since: Date.now() };
      refold();
    } catch {
      // No receipt: the status keeps saying that no request with the lines is recorded.
    }
  });

  pi.on("message_end", async (event) => {
    if (event.message.role === "assistant") replied(event.message.stopReason);
  });
  pi.on("turn_end", async (_e, c) => {
    if (watch.turn()) void review(c);
  });
  pi.on("agent_settled", async (e, c) => {
    if (!e.aborted && watch.settled()) void review(c);
  });

  // A note handed to the agent shows in the transcript as its headline, with details on expand.
  pi.registerMessageRenderer(TYPE, (message, { expanded }, theme) => {
    const d = (message.details ?? {}) as { key?: string; keys?: string[] };
    const keys = d.key ? [d.key] : d.keys ?? [];
    const notes = state.notes.filter((n) => keys.includes(n.key));
    if (!kit || !notes.length) return undefined;
    const k = kit;
    return {
      render(width: number) {
        const out: string[] = [];
        for (const n of notes) {
          out.push(`${theme.fg("warning", "◆")} ${theme.fg("dim", "Note given to the agent ·")} ${n.line}`);
          if (expanded) out.push(...k.wrapTextWithAnsi(n.details, Math.max(10, width - 4)).map((l) => `  ${l}`));
        }
        return out.flatMap((l) => k.wrapTextWithAnsi(l, width)).map((l) => k.truncateToWidth(l, width));
      },
      invalidate() {},
    };
  });

  // --- commands and keys ----------------------------------------------------------------------
  pi.registerCommand("log", {
    description: "Keep a thought in the Binnacle Log. Saved text can be read from the session file.",
    handler: async (args, c) => {
      ctx = c;
      if (!args.trim()) return logPrompt(c);
      keep(args);
      if (c.hasUI) c.ui.notify("Kept in the Log.", "info");
    },
  });

  pi.registerCommand("hud", {
    description: "Binnacle panel: /hud, /hud add <Memory line>, /hud send, /hud withdraw, /hud observer off|panel|forward, /hud close",
    getArgumentCompletions: (p) => ["add ", "send", "withdraw", "close", "observer off", "observer panel", "observer forward"].filter((x) => x.startsWith(p) && x !== p).map((x) => ({ value: x, label: x.trim() })),
    handler: async (args, c) => {
      ctx = c;
      const [word = "", ...rest] = args.trim().split(/\s+/);
      if (word === "close") return panel?.done();
      if (word === "observer") {
        const want = MODES.find((m) => m === rest[0]);
        if (!want) return c.ui.notify(`Observer is ${mode}. /hud observer off stops it; panel does not auto-forward notes; forward can give them to the agent.`, "info");
        try {
          writeMode(want);
        } catch {
          return c.ui.notify(`Could not save observer settings. Still ${mode}.${settingsPath() ? "" : ` ${NO_FOLDER}`}`, "error");
        }
        if (mode !== want) cancelReview();
        setMode(want);
        return c.ui.notify(`Observer ${want === "off" ? "off" : want === "panel" ? "on, no automatic forwarding" : "on, notes may go to the agent"}. This applies to every session.`, "info");
      }
      if (word === "add") {
        const text = clip(rest.join(" "));
        if (!text) return c.ui.notify("Nothing added: write the line after /hud add.", "warning");
        if (state.draft.length >= MEMORY_MAX) return c.ui.notify(`Memory keeps at most ${MEMORY_MAX} lines.`, "warning");
        add({ k: "draft", lines: [...state.draft, text] });
        return c.ui.notify(`Added to Memory. Not sent: /hud send gives it to the agent.`, "info");
      }
      if (word === "withdraw") return sendMemory(c, true);
      if (word === "send") return sendMemory(c);
      return menu(c);
    },
  });

  pi.registerShortcut("alt+h", {
    description: "Binnacle: act on a heads-up, or manage Memory and the Log",
    handler: async (c) => {
      ctx = c;
      await menu(c);
    },
  });
}
