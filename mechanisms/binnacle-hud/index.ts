import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { randomUUID } from "node:crypto";
import { mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { grounded, newest, recordOf, OUTPUT_TOKENS, parseRecheck, parseReply, PROMPT_VERSION, quoted, RECHECK, recheckMessage, repeats, serialize, SYSTEM, TRANSCRIPT_CHARS, userMessage, Watch, type Msg } from "./observer";
import { type Kit, openNotes, Panel, Question } from "./panel";
import { CLOSED, clip, fold, type How, type Mark, MEMORY_MAX, memoryText, type Note, type Rec, records, requestText, SECTION, same, type State, statusOf, TYPE } from "./state";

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
export const settingsPath = () => join(process.env.PI_CODING_AGENT_DIR ?? join(homedir(), ".pi", "agent"), "binnacle-hud.json");
export function readMode(path = settingsPath()): Mode {
  try {
    const v = (JSON.parse(readFileSync(path, "utf-8")) as { observer?: unknown }).observer;
    return MODES.find((m) => m === v) ?? DEFAULT_MODE;
  } catch {
    return DEFAULT_MODE;
  }
}
/**
 * The latest Memory decision saved in the session file, or undefined before Pi creates it. Pi loads a
 * session once, so a window cannot see what another one saved unless it reads the file. Throws when
 * the file's latest decision is older than `newest`, or when a damaged record after it could hold a
 * newer one: an unfinished write, or a decision that Pi appended to one.
 * shortcut: reads the whole file each time; read only the new bytes if that delays requests.
 */
function savedApproval(file: string | undefined, newest: number) {
  if (!file) return undefined;
  let text: string;
  try {
    text = readFileSync(file, "utf-8");
  } catch (e) {
    if ((e as NodeJS.ErrnoException).code === "ENOENT") return undefined;
    throw e;
  }
  let latest: Parameters<typeof fold>[0] = [];
  let damaged: unknown;
  text.split("\n").forEach((line, i, all) => {
    if (!line.includes('"approve"') && (!line || i < all.length - 1)) return;
    try {
      const entry = JSON.parse(line);
      if (!records([entry]).some((r) => r.k === "approve")) return;
      latest = [entry];
      damaged = undefined;
    } catch (e) {
      damaged = e;
    }
  });
  if (damaged) throw damaged;
  const approved = fold(latest, []).approved;
  if ((approved?.at ?? 0) < newest) throw new Error("a newer decision is missing from the session file");
  return approved;
}
function writeMode(mode: Mode, path = settingsPath()) {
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
 * raises what the person should know. The Log never reaches a model; Memory reaches it only
 * after Send; a note goes to the agent unless the agent already stated it.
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
  let trustFrom = 0; // until a decision this new is read from the file, finishWithdrawal() keeps trying to save one
  let decided = 0; // the person's latest decision here. Pi can drop one it fails to save, so Memory stays out until the HUD finds one this new
  let prompts: number[] = []; // when the person sent each prompt this session

  const noteWithdrawal = () => {
    if (ctx?.hasUI) ctx.ui.notify("Memory is withdrawn. When this session opened, it may have been missing a withdrawal. Run /hud send to approve the draft again.", "warning");
  };
  const refold = () => {
    if (!ctx) return;
    const failed = state.saved === "unknown";
    state = fold(ctx.sessionManager.getEntries(), ctx.sessionManager.getBranch());
    try {
      const approved = savedApproval(ctx.sessionManager.getSessionFile(), Math.max(trustFrom, decided, state.approved?.at ?? 0));
      if (approved !== undefined) {
        Object.assign(state, { approved, saved: "read" });
        if (trustFrom && !approved?.lines.length) noteWithdrawal();
        trustFrom = 0;
      } else if (trustFrom || (state.approved?.at ?? 0) < decided) throw new Error("the latest decision is missing");
    } catch {
      state.saved = "unknown";
      state.delivered = null;
      if (!failed && ctx.hasUI) ctx.ui.notify("Memory is left out of requests: its latest decision could not be confirmed. If this continues, run /hud withdraw, or /hud send to approve new lines.", "warning");
    }
    paint();
  };
  const add = (rec: Rec) => {
    pi.appendEntry(TYPE, rec);
    refold();
  };
  // Pi's appendEntry can return before anything is written. refold() checks the file.
  const nextAt = () => Math.max(Date.now(), (state.approved?.at ?? 0) + 1, (state.delivered?.at ?? 0) + 1);
  const decide = (lines: string[], at = nextAt()) => {
    const rec: Rec = { k: "approve", lines, at };
    add(rec);
    if (state.saved === "unknown") add(rec); // the first copy may be joined to a damaged record, which ends that line
  };

  // Pi creates the file with the first message written last. If a reopened file has no message, that
  // save may have stopped after a Send and before its withdrawal. Later messages would hide this, so
  // the HUD tries to save a withdrawal on opening, then before each request.
  const finishWithdrawal = () => {
    if (!trustFrom) return;
    try {
      decide([]);
    } catch {
      refold(); // Memory stays out of requests, and the next call tries again
    }
  };

  // --- surfaces -------------------------------------------------------------------------------
  function paint() {
    if (!ctx?.hasUI) return;
    const t = ctx.ui.theme;
    const fresh = state.notes.filter((n) => !n.mark && prompts.filter((p) => p > n.at).length < STRIP_PROMPTS).at(-1);
    const parts: string[] = [];
    const memory = statusOf(state).strip;
    if (memory) parts.push(memory);
    const open = state.notes.filter((n) => !CLOSED.has(n.mark)).length;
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
    if (state.saved === "unknown" || state.approved?.lines.length) rows.set("Withdraw approved Memory", () => sendMemory(c, true));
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
      const recent = state.log.slice(-10).reverse();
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
    if (!opened || CLOSED.has(opened.mark)) return;
    n = opened;
    if (!n.mark) markNote(n.key, "read");
    const head = [n.line, n.stakes && `Why it matters: ${n.stakes}`, n.decision && `Your call: ${n.decision}`].filter(Boolean);
    const body = [...head, "", n.details, n.evidence ? `\nFrom the record: “${n.evidence}”` : "", `\n${n.how}`].join("\n");
    // Copy comes first: Enter makes the first choice even when the window is too short to show it.
    const options = [COPY, ...(SENT.has(n.how) ? [] : [SEND]), ...NOTE_MARKS.map(([label]) => label)];
    const pick = await c.ui.select(body, options);
    if (epoch !== branchEpoch) return;
    const latest = current();
    if (!latest || CLOSED.has(latest.mark)) return;
    if (pick === SEND) {
      if (SENT.has(latest.how)) return c.ui.notify("This note was already sent.", "info");
      // Steer a busy agent before its next model call; start a turn on an idle one.
      try {
        pi.sendMessage({ customType: TYPE, content: quoted(n), display: true, details: { key: n.key } }, { deliverAs: "steer", triggerTurn: true });
      } catch {
        return c.ui.notify("Could not send the heads-up. It remains in the panel.", "error");
      }
      add({ k: "how", key: n.key, how: "you sent it" });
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
    const text = await dialog(() => c.ui.input("Keep a thought in the Log", "never reaches the model"));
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
    if (withdraw && state.saved !== "unknown" && !state.approved?.lines.length) return c.ui.notify("No approved Memory to withdraw.", "info");
    if (state.saved !== "unknown" && !state.draft.length && !state.approved?.lines.length) return c.ui.notify("Memory is empty.", "info");
    if (!c.hasUI || confirming) return;
    const lines = withdraw ? [] : [...state.draft];
    const ticket = (confirming = Symbol());
    try {
      const title = lines.length ? "Send Memory" : "Withdraw Memory";
      const question = lines.length
        ? `Give these lines to the agent’s instructions?\n\n${lines.map(l => `- ${l}`).join("\n")}`
        : `Remove approved Memory from future prompts? Your draft stays.\n\n${state.approved?.lines.join("\n") ?? ""}`;
      const n = state.approved?.lines.length;
      const short = lines.length
        ? "Not sent. This window is too short to show every line. Make it taller, or close this and shorten the draft."
        : `Remove all approved Memory for this session${n ? ` (${n} ${n === 1 ? "line" : "lines"})` : ""} from future prompts? Your draft stays.`;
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
      refold();
      let refused = "";
      try {
        decide(lines, (decided = nextAt()));
      } catch (error) {
        refused = ` (${error})`;
        refold(); // Pi can report an error after it saves the record
      }
      if (state.saved === "unknown") return c.ui.notify(`Your ${lines.length ? "Send" : "withdrawal"} could not be confirmed in the session file${refused}. This window leaves Memory out of requests until it can confirm a decision at least this new. An older decision may be used after you run /reload, if you reopen, copy or switch sessions, or in another window. Try again. If Pi cannot save messages either, start a new session.`, "error");
      const kept = state.saved === "none" ? " Not saved to a file: none exists for this session." : " Saved to the session file.";
      c.ui.notify(`${lines.length ? "Approved." : "Withdrawn."}${kept} The next request Pi prepares ${lines.length ? "can include these lines" : "leaves the lines out"}.`, "info");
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
  type EntryLike = { id: string; type: string; message?: Msg; summary?: string; customType?: string; content?: unknown };

  const msgs = (es: readonly EntryLike[]): Msg[] =>
    es.flatMap((e): Msg[] =>
      e.type === "message" && e.message ? [e.message]
      : e.type === "custom_message" ? [{ role: "custom", customType: e.customType, content: e.content }]
      : []);

  function lookAt(branch: readonly EntryLike[]) {
    const from = state.reviewedUpTo ? branch.findIndex((e) => e.id === state.reviewedUpTo) + 1 : 0;
    const lastCompaction = branch.findLastIndex((e) => e.type === "compaction");
    const start = Math.max(from, lastCompaction + 1);
    const fresh = msgs(branch.slice(start));
    const hasRequest = fresh.some((m) => m.role === "user");
    const before = hasRequest ? undefined : msgs(branch.slice(0, start)).findLast((m) => m.role === "user");
    return {
      request: before ? serialize([before], TYPE).replace(/^\[Person\]: /, "") : "",
      summary: lastCompaction >= 0 ? String(branch[lastCompaction]!.summary ?? "") : "",
      turns: newest(serialize(fresh, TYPE), TRANSCRIPT_CHARS),
      upTo: branch.at(-1)?.id,
    };
  }

  async function review(c: ExtensionContext) {
    if (looking || mode === "off" || !c.hasUI || !c.model) return;
    const branch = c.sessionManager.getBranch() as unknown as EntryLike[];
    const look = lookAt(branch);
    if (!look.upTo || !look.turns.trim()) return;
    watch.reviewed();
    const by = (m?: Mark) => state.notes.filter((n) => n.mark === m).map((n) => n.line);
    const text = userMessage({ ...look, raised: state.notes.filter((n) => !n.mark || n.mark === "read").map((n) => n.line), known: [...by("known"), ...by("useful")], dismissed: by("dismissed") });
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
  // read. A note they settled is recorded as stale and never shown.
  async function stillHolds(c: ExtensionContext, note: { line: string; details: string }, readUpTo: string, signal: AbortSignal): Promise<boolean> {
    for (let pass = 0; pass < RECHECKS_MAX; pass++) {
      const branch = c.sessionManager.getBranch() as unknown as EntryLike[];
      const turns = serialize(msgs(branch.slice(branch.findIndex((e) => e.id === readUpTo) + 1)), TYPE);
      if (!turns.trim()) return true;
      readUpTo = branch.at(-1)!.id;
      const reply = await c.modelRegistry.complete(
        c.model!,
        { systemPrompt: RECHECK, messages: [{ role: "user", content: [{ type: "text", text: recheckMessage(note, newest(turns, TRANSCRIPT_CHARS)) }], timestamp: Date.now() }] },
        { signal, maxTokens: OUTPUT_TOKENS, cacheRetention: "none", sessionId: `${TYPE}-recheck-${Date.now()}` },
      );
      if (signal.aborted) return false;
      if (reply.stopReason === "error" || reply.stopReason === "aborted") return true; // the note was grounded; a failed check keeps it
      const v = parseRecheck(reply.content.filter((b) => b.type === "text").map((b) => (b as { text: string }).text).join("\n"));
      if (!v.holds) {
        add({ k: "stale", line: note.line, why: v.why, version: PROMPT_VERSION });
        return false;
      }
    }
    // shortcut: an agent still moving after RECHECKS_MAX rereads gets the note as last read; holding it until agent_end would close this.
    return true;
  }

  // A note the agent already stated is for the person only. Otherwise a busy agent gets it
  // before its next model call; an idle one gets it with the person's next message.
  function deliver(c: ExtensionContext, note: Note) {
    let how: How = "for you only";
    if (!note.agentKnows && mode === "forward") {
      if (c.isIdle()) how = "waits for your next message";
      else {
        try {
          pi.sendMessage({ customType: TYPE, content: quoted(note), display: true, details: { key: note.key } }, { deliverAs: "steer" });
          how = "steered into the run";
        } catch {
          how = "waits for your next message";
        }
      }
    }
    add({ k: "note", note: { ...note, how } });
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
  pi.on("session_start", async (event, c) => {
    leaveBranch();
    ctx = c;
    prompts = [];
    mode = readMode();
    trustFrom = decided = 0;
    refold();
    if (state.approved?.lines.length && !c.sessionManager.getEntries().some((e) => e.type === "message" && ["user", "assistant"].includes(e.message.role))) {
      if (state.saved !== "none") {
        trustFrom = state.approved.at + 1;
        finishWithdrawal();
      } else if (event.reason === "fork") {
        // Pi writes no file for a copy until its first message, so there is nothing to read back.
        decide([]);
        noteWithdrawal();
      }
    }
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
    ctx = undefined;
  });

  pi.on("before_agent_start", async (event, c) => {
    ctx = c;
    const sections = event.systemPromptOptions.sections ?? (event.systemPromptOptions.sections = {});
    refold();
    finishWithdrawal();
    if (state.saved !== "unknown" && state.approved?.lines.length) sections[SECTION] = memoryText(state.approved);
    else delete sections[SECTION];
    if (event.messageType !== "user") return;
    prompts.push(Date.now());
    paint();
    const waiting = mode === "forward" ? state.notes.filter((n) => n.how === "waits for your next message" && !CLOSED.has(n.mark)) : [];
    if (!waiting.length) return;
    for (const n of waiting) add({ k: "how", key: n.key, how: "sent with your message" });
    return { message: { customType: TYPE, content: waiting.map(quoted).join("\n\n"), display: true, details: { keys: waiting.map((n) => n.key) } } };
  });

  // Pi keeps each earlier value of a section, and models with supportsMidConvoSystemMessages are
  // sent them all (1.7.0). A later handler can still change what this one returns and records.
  pi.on("context_with_system", async (event) => {
    refold();
    finishWithdrawal();
    const snap = state.approved;
    const all = event.messages as Array<{ sections?: Record<string, string | null> }>;
    const has = (m: (typeof all)[number]) => SECTION in (m.sections ?? {});
    const last = all.findLastIndex(has);
    const text = state.saved !== "unknown" && snap?.lines.length && all[last]?.sections?.[SECTION] ? requestText(snap) : "";
    const messages = all.map((m, i) => {
      if (!has(m)) return m;
      const sections = { ...m.sections };
      if (i === last && text) sections[SECTION] = text;
      else delete sections[SECTION];
      return { ...m, sections };
    });
    if (state.saved !== "unknown" && snap && state.delivered?.at !== snap.at && (text || !snap.lines.length)) {
      try {
        add({ k: "delivered", at: snap.at, since: Date.now() });
      } catch {
        // The next request tries again. Throwing here would make Pi send the messages this hook was given.
      }
    }
    return last < 0 ? undefined : { messages: messages as typeof event.messages };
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
    description: "Keep a thought in the Binnacle Log. It never reaches the model.",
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
        if (!want) return c.ui.notify(`Observer is ${mode}. /hud observer off stops it; panel keeps notes with you; forward also gives them to the agent.`, "info");
        try {
          writeMode(want);
        } catch {
          return c.ui.notify(`Could not save observer settings. Still ${mode}.`, "error");
        }
        if (mode !== want) cancelReview();
        mode = want;
        // A note queued for the agent stays with the person once forwarding stops.
        if (want !== "forward") for (const n of state.notes.filter((x) => x.how === "waits for your next message")) add({ k: "how", key: n.key, how: "for you only" });
        return c.ui.notify(`Observer ${want === "off" ? "off" : want === "panel" ? "on, notes stay with you" : "on, notes also go to the agent"}. This applies to every session.`, "info");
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
