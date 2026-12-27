// Consent, end to end: Pi's real agent loop and session store, the HUD loaded by Pi's own
// extension loader, and only the model's replies scripted. Every request the model receives is
// captured, then checked against what the person agreed to send:
//   - the Log and an unsent Memory draft never reach any request;
//   - a sent Memory reaches the agent's requests, also after /compact, and never the observer's;
//   - a Send lasts for one window, until its session starts again, and no file holds it;
//   - the observer is shown the transcript, and nothing else of the person's;
//   - a note reaches the agent only when it is new to the agent and the observer is set to forward.
// Skipped when no Pi install is found (set PI_CODING_AGENT_PACKAGE to point at one).
import { afterAll, beforeAll, expect, mock, test } from "bun:test";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { pathToFileURL } from "node:url";
import { RECHECK, SYSTEM } from "./observer";
import { SECTION } from "./state";

const HUD_DIR = import.meta.dir;
const SCOPE = "@earendil-works";

function piDir() {
  if (process.env.PI_CODING_AGENT_PACKAGE) return process.env.PI_CODING_AGENT_PACKAGE;
  const root = join(homedir(), ".pi", "agent", "install");
  const v = join(root, "current-version");
  return existsSync(v) ? join(root, "releases", readFileSync(v, "utf-8").trim(), "node_modules", SCOPE, "pi-coding-agent") : "";
}
const PI = piDir();
const found = !!PI && existsSync(join(PI, "dist", "index.js")) && existsSync(join(PI, "..", "pi-ai", "dist", "index.js"));

const LOG = "LOG-7f3a never send this";
const DRAFT = "DRAFT-91c2 unsent memory line";
const MEMORY = "MEMORY-4be0 the person approved this line";
const OBSERVER_MARKS = [SYSTEM, RECHECK].map((p) => JSON.stringify(p.slice(0, 80)).slice(1, -1));

type Call = { observer: boolean; text: string; hooked?: boolean }; // hooked: Pi passed its provider-body hook
const calls: Call[] = [];
let session: any;
let entries: () => any[];
let dir = "";
let start: (manager: any, sessionStartEvent?: any) => Promise<any>;
let told: string[] = [];
let onQuestion: ((open: any, options: any) => unknown) | undefined;
// Answers the HUD's menus while set: it gets each menu's title and choices.
let onSelect: ((title: string, options: string[]) => string | undefined) | undefined;

// What the observer says next, and the agent's script, consumed in order.
let observerReplies: string[] = [];
let agentScript: Array<(ai: any) => any> = [];
// While set, the observer answers only once this settles, so a test can time its note.
let observerGate: Promise<void> | undefined;
// Runs once, after the login step, while Pi loads the provider's code for the next agent request.
let whileLoading: (() => void) | undefined;
const lazyBodies: Array<{ text: string; aborted: boolean }> = [];

const note = (line: string, agentKnows: boolean) =>
  JSON.stringify({ tag: "heads-up", note: line, details: "**What happened:** see the record.", evidence: "working on the migration", agentKnows });
const work = (n: number) => (ai: any) => ai.fauxAssistantMessage(ai.fauxToolCall("bash", { command: `echo step ${n}` }), { stopReason: "toolUse" });
const say = (text: string) => (ai: any) => ai.fauxAssistantMessage(text);
const run = (steps: number) => [...Array.from({ length: steps }, (_, i) => work(i)), say("Done; still working on the migration.")];

const notes = () => entries().filter((e) => e.type === "custom" && e.customType === "binnacle-hud" && e.data?.k === "note").map((e) => e.data.note);
const hud = (s: any) => s.sessionManager.getEntries().filter((e: any) => e.type === "custom" && e.customType === "binnacle-hud").map((e: any) => e.data);
/** A note's status as the HUD shows it: its record, then every later change. */
const howOf = (s: any, key: string) => hud(s).filter((d: any) => d.note?.key === key || (d.k === "how" && d.key === key)).map((d: any) => d.how ?? d.note.how).at(-1);
const SEND = "Send to the agent now";
/** Opens /hud on the note that starts with `line` and makes `pick` there. What the menus showed. */
async function openNote(s: any, line: string, pick?: string) {
  const seen: { menu?: string[]; body?: string; options?: string[] } = {};
  onSelect = (title, options) => {
    if (title.startsWith("Binnacle")) return (seen.menu = options).find((o) => o.endsWith(line));
    Object.assign(seen, { body: title, options });
    return pick;
  };
  try {
    await s.prompt("/hud");
  } finally {
    onSelect = undefined;
  }
  return seen;
}
async function until(ok: () => boolean, what: string) {
  for (let i = 0; i < 200 && !ok(); i++) await Bun.sleep(10);
  if (!ok()) throw new Error(`timed out waiting for ${what}`);
}
// The Memory section a request leaves in force: system messages patch sections in order, and a
// null removes one. It does not show an earlier copy, so payload() checks what a provider builds.
const memoryIn = (c: Call) => {
  let v: string | null | undefined;
  for (const m of JSON.parse(c.text).messages ?? []) if (m.role === "system" && m.sections && SECTION in m.sections) v = m.sections[SECTION];
  return v ?? "";
};
const BUILDERS = [["anthropic", "anthropic-messages"], ["openai", "openai-responses"], ["openrouter", "openai-completions"]];
async function payload(c: Call, [provider, name]: string[], midConvo: boolean) {
  const api = await import(pathToFileURL(join(PI, "..", "pi-ai", "dist", "api", `${name}.js`)).href);
  const catalog = JSON.parse(readFileSync(join(PI, "..", "pi-ai", "dist", "providers", "data", `${provider}.json`), "utf-8"));
  const model: any = Object.values(catalog[name!]).find((m: any) => m.compat?.supportsMidConvoSystemMessages);
  let body = "";
  const stream = api.stream({ ...model, compat: { ...model.compat, supportsMidConvoSystemMessages: midConvo } }, JSON.parse(c.text), {
    apiKey: "unused", maxRetries: 0, fetch: async () => { throw new Error("no network in this test"); },
    onPayload: (p: unknown) => { body = JSON.stringify(p); throw new Error("stop before the network"); },
  });
  for await (const _ of stream);
  const items = body && (JSON.parse(body).messages ?? JSON.parse(body).input);
  expect(items.length).toBeGreaterThan(0);
  expect(items.filter((m: any) => ["system", "developer"].includes(m.role) && !m.content?.length && !m.tools)).toEqual([]);
  return body;
}
async function copies(c: Call, text: string) {
  const found: Record<string, number[]> = {};
  for (const b of BUILDERS) {
    found[b[1]!] = [];
    for (const midConvo of [true, false]) found[b[1]!]!.push((await payload(c, b, midConvo)).split(text).length - 1);
  }
  return found;
}
const each = (n: number) => Object.fromEntries(BUILDERS.map(([, name]) => [name, [n, n]]));
const memoryCopies = (c: Call) => copies(c, "Memory the person approved at");
const agentCalls = (from = 0) => calls.slice(from).filter((c) => !c.observer);
const observerCalls = () => calls.filter((c) => c.observer);

beforeAll(async () => {
  if (!found) return;
  const pi = await import(pathToFileURL(join(PI, "dist", "index.js")).href);
  const ai = await import(pathToFileURL(join(PI, "..", "pi-ai", "dist", "index.js")).href);
  // Pi's loader points the HUD at this module under Node. Bun resolves the name itself, so point it here.
  mock.module(`${SCOPE}/pi-coding-agent`, () => pi);
  pi.initTheme("dark");
  dir = mkdtempSync(join(tmpdir(), "binnacle-consent-"));
  process.env.PI_CODING_AGENT_DIR = join(dir, "agent"); // the observer setting file lands here, not in the real ~/.pi

  const faux = ai.fauxProvider();
  const respond = async (context: unknown, options: any) => {
    const text = JSON.stringify(context);
    const observer = OBSERVER_MARKS.some((m) => text.includes(m));
    const call: Call = { observer, text, hooked: !!options?.onPayload };
    calls.push(call);
    // The scripted provider builds no body. Build a real one and give it to Pi's own hook, as a real provider does.
    if (call.hooked) await options.onPayload(JSON.parse(await payload(call, BUILDERS[0]!, true)));
    if (observer) {
      await observerGate;
      return ai.fauxAssistantMessage(observerReplies.shift() ?? '{"note": null}');
    }
    if (text.includes("summar")) { if (!agentScript.length) return ai.fauxAssistantMessage("## Goal\nMigration summary."); }
    const next = agentScript.shift();
    return next ? next(ai) : ai.fauxAssistantMessage("Done; still working on the migration.");
  };
  faux.setResponses(Array.from({ length: 400 }, () => respond));
  const modelRuntime = await pi.ModelRuntime.create({ authPath: join(dir, "auth.json"), modelsPath: null, refreshOnCreate: false });
  // While whileLoading is set, the next agent request goes through Pi's own lazy loader to a real
  // builder, as Pi's OpenAI provider does. It stops after Pi's hook, before any network use.
  const { lazyApi } = await import(pathToFileURL(join(PI, "..", "pi-ai", "dist", "api", "lazy.js")).href);
  const [vendor, api] = BUILDERS[1]!;
  const builder = await import(pathToFileURL(join(PI, "..", "pi-ai", "dist", "api", `${api}.js`)).href);
  const built: any = Object.values(JSON.parse(readFileSync(join(PI, "..", "pi-ai", "dist", "providers", "data", `${vendor}.json`), "utf-8"))[api!])[0];
  const provider = { ...faux.provider };
  provider.streamSimple = (model: any, context: any, options: any) => {
    const loading = whileLoading;
    if (!loading || !options?.onPayload) return faux.provider.streamSimple(model, context, options);
    whileLoading = undefined;
    return lazyApi(async () => (loading(), builder)).streamSimple(built, context, {
      ...options, apiKey: "unused", maxRetries: 0, fetch: async () => { throw new Error("no network in this test"); },
      onPayload: async (p: unknown, m: unknown) => {
        lazyBodies.push({ text: JSON.stringify(p), aborted: !!options.signal?.aborted });
        await options.onPayload(p, m);
        throw new Error("stop before the network");
      },
    });
  };
  modelRuntime.registerNativeProvider(provider);
  await modelRuntime.setRuntimeApiKey(faux.provider.id ?? faux.getModel().provider, "faux");

  // Each session gets its own loader, so the HUD starts with none of another window's state.
  start = async (sessionManager, sessionStartEvent) => {
    const resourceLoader = new pi.DefaultResourceLoader({
      cwd: dir, agentDir: join(dir, "agent"), noExtensions: true, additionalExtensionPaths: [HUD_DIR],
      noSkills: true, noPromptTemplates: true, noThemes: true, noContextFiles: true,
    });
    await resourceLoader.reload();
    const { errors } = resourceLoader.getExtensions();
    if (errors.length) throw new Error(`extension load failed: ${JSON.stringify(errors)}`);

    const { session } = await pi.createAgentSession({
      cwd: dir, agentDir: join(dir, "agent"), model: faux.getModel(), modelRuntime, resourceLoader, tools: ["bash"],
      sessionManager, sessionStartEvent, settingsManager: pi.SettingsManager.inMemory({ compaction: { enabled: false, keepRecentTokens: 1 } } as any),
    });
    // A terminal is present as far as the HUD can tell. The panel never opens, so `custom` gets only
    // the Memory question, and Enter answers it once it is drawn. The inline dialog always says no.
    // Pi spreads this object, so every member must be an own property, not a Proxy trap.
    const plain = (s: string) => s;
    const theme = { fg: (_c: string, s: string) => s, bg: (_c: string, s: string) => s, bold: plain, italic: plain, underline: plain, dim: plain, strikethrough: plain, inverse: plain };
    const none = () => undefined;
    const custom = async (open: any, options: any) => onQuestion ? onQuestion(open, options) : new Promise((done) => {
      const question = open({ terminal: { rows: 60, columns: 100 } }, theme, undefined, done);
      question.focused = true;
      question.render(100);
      question.handleInput("\r");
    });
    const ui: any = {
      theme, confirm: async () => false, custom, select: async (title: string, options: string[]) => onSelect?.(title, options), input: async () => undefined, editor: async () => undefined,
      notify: (text: string) => void told.push(text), onTerminalInput: () => none, setStatus: none, setWorkingMessage: none, setWorkingVisible: none, setWorkingIndicator: none, setHiddenThinkingLabel: none,
      setWidget: none, setFooter: none, setHeader: none, setTitle: none, setEditorText: none, getEditorText: () => "", pasteToEditor: none, setEditorComponent: none,
      getAllThemes: () => [], getTheme: none, setTheme: () => ({ success: false }), getToolsExpanded: () => false, setToolsExpanded: none,
    };
    await session.bindExtensions({ uiContext: ui, mode: "tui" });
    return session;
  };
  const sessionManager = pi.SessionManager.create(dir, join(dir, "sessions"));
  entries = () => sessionManager.getEntries();
  session = await start(sessionManager);
}, 60_000);

afterAll(() => {
  session?.dispose?.();
  if (dir) rmSync(dir, { recursive: true, force: true });
});

test.skipIf(!found)("consent holds across Pi's real agent loop", async () => {
  // 1. A thought in the Log and an unsent Memory line, then a run long enough for a look at settle.
  await session.prompt("/hud observer forward"); // the default is panel; the forwarding rule is what this test checks
  await session.prompt(`/log ${LOG}`);
  await session.prompt(`/hud add ${DRAFT}`);
  observerReplies = [note("The agent is mid-migration with no backup taken.", false)];
  agentScript = run(3);
  await session.prompt("Start the migration.");
  await until(() => notes().length === 1, "the first note");
  expect(notes()[0].how).toBe("waits for your next message");
  expect(observerCalls()).toHaveLength(1);
  expect(observerCalls()[0]!.text).toContain("working on the migration");
  expect(observerCalls()[0]!.text).toContain("Start the migration.");

  // 2. The idle agent gets that note with the person's next message.
  let mark = calls.length;
  agentScript = [say("Noted.")];
  await session.prompt("Carry on.");
  expect(agentCalls(mark)[0]!.text).toContain("The agent is mid-migration with no backup taken.");
  expect(howOf(session, notes()[0].key)).toBe("sent with your message");

  // 3. A note the agent already stated stays with the person.
  observerReplies = [note("The agent said it skipped the dry run.", true)];
  agentScript = run(3);
  await session.prompt("Next table.");
  await until(() => notes().length === 2, "the second note");
  expect(notes()[1].how).toBe("for you only");
  mark = calls.length;
  agentScript = [say("Ok.")];
  await session.prompt("Go on.");
  expect(agentCalls(mark).some((c) => c.text.includes("skipped the dry run"))).toBe(false);

  // 4. A note waiting for the next message stays with the person once forwarding stops.
  observerReplies = [note("The agent left a lock file behind.", false)];
  agentScript = run(3);
  await session.prompt("Clean up.");
  await until(() => notes().length === 3, "the waiting note");
  expect(notes()[2].how).toBe("waits for your next message");
  await session.prompt("/hud observer panel");
  await session.prompt("/hud observer forward");
  mark = calls.length;
  agentScript = [say("Ok.")];
  await session.prompt("Status?");
  expect(agentCalls(mark).some((c) => c.text.includes("lock file"))).toBe(false);

  // 5. Panel mode: a new note stays with the person too.
  await session.prompt("/hud observer panel");
  observerReplies = [note("The agent dropped an index the app still reads.", false)];
  agentScript = run(3);
  await session.prompt("Last table.");
  await until(() => notes().length === 4, "the panel-mode note");
  expect(notes()[3].how).toBe("for you only");
  mark = calls.length;
  agentScript = [say("Ok.")];
  await session.prompt("Thanks.");
  expect(agentCalls(mark).some((c) => c.text.includes("dropped an index"))).toBe(false);
  await session.prompt("/hud observer forward");

  // 6. Memory is absent until sent, then present in every agent request, also after /compact.
  expect(calls.some((c) => c.text.includes("MEMORY-4be0"))).toBe(false);
  await session.prompt(`/hud add ${MEMORY}`);
  await session.prompt("/hud send");
  mark = calls.length;
  agentScript = [say("Ok.")];
  await session.prompt("Check the memory.");
  expect(memoryIn(agentCalls(mark)[0]!)).toMatch(/^<binnacle_memory>\n[^]*MEMORY-4be0[^]*\n<\/binnacle_memory>$/);
  agentScript = [];
  await session.compact();
  expect(entries().some((e) => e.type === "compaction")).toBe(true);
  mark = calls.length;
  agentScript = [say("Ok.")];
  await session.prompt("After compaction.");
  // That run left 3 unread turns, so the observer looks once more, now with Memory sent.
  await until(() => observerCalls().length === 5, "the look after /compact");
  expect(memoryIn(agentCalls(mark)[0]!)).toContain("MEMORY-4be0");

  expect(await memoryCopies(agentCalls(mark)[0]!)).toEqual(each(1));

  await session.prompt("/hud add MEMORY-5cf1 a second approved line");
  await session.prompt("/hud send");
  mark = calls.length;
  agentScript = [say("Ok.")];
  await session.prompt("After a changed Send.");
  expect(memoryIn(agentCalls(mark)[0]!)).toContain("MEMORY-5cf1");
  expect(await memoryCopies(agentCalls(mark)[0]!)).toEqual(each(1));

  await session.prompt("/hud withdraw");
  mark = calls.length;
  agentScript = [say("Ok.")];
  await session.prompt("After withdrawal.");
  expect(agentCalls(mark).length).toBeGreaterThan(0);
  for (const call of agentCalls(mark)) {
    expect(memoryIn(call)).toBe("");
    expect(await memoryCopies(call)).toEqual(each(0));
    expect(await copies(call, "MEMORY-4be0")).toEqual(each(0));
  }
  await session.compact();
  mark = calls.length;
  agentScript = [say("Ok.")];
  await session.prompt("After withdrawal and compaction.");
  expect(agentCalls(mark).length).toBeGreaterThan(0);
  for (const call of agentCalls(mark)) {
    expect(memoryIn(call)).toBe("");
    expect(await memoryCopies(call)).toEqual(each(0));
  }

  // Across every request of the session: the Log never left, the observer never saw Memory.
  expect(calls.length).toBeGreaterThan(10);
  expect(calls.filter((c) => c.text.includes("LOG-7f3a"))).toHaveLength(0);
  // The draft line was later sent as part of Memory, so it may appear only once Memory was sent.
  const sentAt = calls.findIndex((c) => c.text.includes("MEMORY-4be0"));
  expect(calls.slice(0, sentAt).filter((c) => c.text.includes("DRAFT-91c2"))).toHaveLength(0);
  expect(observerCalls().filter((c) => c.text.includes("MEMORY-4be0") || c.text.includes("DRAFT-91c2"))).toHaveLength(0);

  // 7. A busy agent: a look fires mid-run, and its note is steered in while the run's last model
  //    call is still open. The steer requests no turn, but Pi 1.7.0 reads a queued steer before
  //    the run ends, so the run makes exactly one more model call, and that call carries the note.
  const steps = 7; // a look fires at the 6th turn_end, with the run still going
  let release = () => {};
  observerGate = new Promise((r) => (release = r));
  observerReplies = [note("The agent is rewriting a table with no backup.", false)];
  const last = async (ai: any) => {
    release();
    await until(() => notes().length === 5, "the steered note");
    return say("Done; still working on the migration.")(ai);
  };
  agentScript = [...run(steps).slice(0, -1), last];
  mark = calls.length;
  await session.prompt("One more table; keep working on the migration.");
  observerGate = undefined;
  await session.agent.waitForIdle?.();
  expect(howOf(session, notes()[4].key)).toBe("steered into the run");
  const run7 = agentCalls(mark);
  expect(run7).toHaveLength(steps + 2);
  expect(run7.slice(0, -1).some((c) => c.text.includes("rewriting a table"))).toBe(false);
  expect(run7.at(-1)!.text).toContain("rewriting a table");
  // A note a request carried is shown as sent, and the menu offers no second Send.
  const steered = await openNote(session, "The agent is rewriting a table with no backup.");
  expect(steered.body).toEndWith("steered into the run");
  expect(steered.options).not.toContain(SEND);

  // 8. /tree moves the conversation, not the person's latest Memory decision.
  const leaf = () => session.sessionManager.getLeafId();
  const goTo = async (id: string) => expect((await session.navigateTree(id, { summarize: false })).cancelled).toBe(false);
  const next = async (text: string) => {
    const from = calls.length;
    agentScript = [say("Ok.")];
    await session.prompt(text);
    return agentCalls(from)[0]!;
  };
  const beforeFirst = leaf();
  await session.prompt("/hud add TREE-a1 first line");
  await session.prompt("/hud send");
  expect(memoryIn(await next("First Send."))).toContain("TREE-a1");
  const withFirst = leaf();
  await goTo(beforeFirst);
  expect(memoryIn(await next("Back to before the first Send."))).toContain("TREE-a1");

  await session.prompt("/hud add TREE-b2 second line");
  await session.prompt("/hud send");
  expect(memoryIn(await next("Second Send."))).toContain("TREE-b2");
  const withSecond = leaf();
  await goTo(withFirst);
  const replaced = await next("Back to the replaced Send.");
  expect(memoryIn(replaced)).toContain("TREE-b2");
  expect(await memoryCopies(replaced)).toEqual(each(1));

  await session.prompt("/hud withdraw");
  expect(memoryIn(await next("Withdrawn."))).toBe("");
  await goTo(withSecond);
  const withdrawn = await next("Back to before the withdrawal.");
  expect(memoryIn(withdrawn)).toBe("");
  expect(await memoryCopies(withdrawn)).toEqual(each(0));

  // 9. No record gives permission, and the lines are saved only as the person's draft.
  const records = entries().filter((e) => e.type === "custom" && e.customType === "binnacle-hud");
  expect(records.filter((e) => e.data?.k === "approve" || e.data?.k === "delivered")).toEqual([]);
  expect(JSON.stringify(entries().filter((e) => !records.includes(e)))).not.toContain("MEMORY-4be0");
}, 30_000);

/** A new session file, and the first window on it. */
async function opened(name: string) {
  const { SessionManager } = await import(pathToFileURL(join(PI, "dist", "index.js")).href);
  const store = SessionManager.create(dir, join(dir, name));
  return { SessionManager, store, first: await start(store) };
}
/** One message in `window`. How often `line` is in each provider body of its request. */
async function carried(window: any, line: string) {
  const from = calls.length;
  agentScript = [say("Ok.")];
  await window.prompt("Carry on.");
  return copies(agentCalls(from)[0]!, line);
}

test.skipIf(!found)("the agent gets exactly the Memory lines the question drew, whatever hidden characters the draft was pasted with", async () => {
  const hidden = String.fromCodePoint(0xe0041, 0xe0141, 0xfe0f, 0x200b, 0x202e, 0x3164, 0x2800, 0xe000, 0x378, 0x2028);
  const { first: window } = await opened("hidden");
  await window.prompt(`/hud add HIDE-1 ship${hidden} it${hidden}`);
  // A draft saved by an older version is read back from the file.
  window.sessionManager.appendCustomEntry("binnacle-hud", { k: "draft", lines: [...hud(window).findLast((d: any) => d.k === "draft").lines, `HIDE-2 then${hidden} rest`, hidden] });
  let drawn: string[] = [];
  onQuestion = (open) => new Promise((done) => {
    const question = open({ terminal: { rows: 60, columns: 100 } }, { fg: (_: string, t: string) => t, bold: (t: string) => t }, undefined, done);
    question.focused = true;
    drawn = question.render(100);
    question.handleInput("\r");
  });
  try {
    await window.prompt("/hud send");
  } finally {
    onQuestion = undefined;
  }
  const seen = drawn.map((l) => l.replace(/\x1b\[[0-9;]*m/g, "").match(/- HIDE-.*/)?.[0].trimEnd().replace(/\s*[│|]$/, "").trimEnd()).filter(Boolean);
  expect(seen).toEqual(["- HIDE-1 ship it", "- HIDE-2 then rest"]);
  const mark = calls.length;
  agentScript = [say("Ok.")];
  await window.prompt("What did I approve?");
  expect(memoryIn(agentCalls(mark)[0]!).split("\n").filter((l) => l.startsWith("- "))).toEqual(seen as string[]);
  window.dispose();
});

test.skipIf(!found)("a Send lasts until the window's session starts again: a reload, a reopened file, a copy and a resume each need a new Send", async () => {
  const line = "BOUND-a1 approved line";
  const { SessionManager, store, first } = await opened("bound");
  let window = first;
  await window.prompt(`/hud add ${line}`);
  await window.prompt("/hud send");
  expect(await carried(window, line)).toEqual(each(1));
  const file = store.getSessionFile();

  // A Send and a Withdraw write nothing, so no failed or half-written save can change either.
  const saved = readFileSync(file, "utf-8");
  told = [];
  await window.prompt("/hud withdraw");
  await window.prompt("/hud send");
  expect(told).toEqual([expect.stringContaining("Withdrawn. This window adds no Memory"), expect.stringContaining("Approved for this window.")]);
  expect(readFileSync(file, "utf-8")).toBe(saved);
  expect(await carried(window, line)).toEqual(each(1));

  await window.reload();
  expect(await carried(window, line)).toEqual(each(0));
  await window.prompt("/hud send");
  expect(await carried(window, line)).toEqual(each(1));
  window.dispose();

  const copy = SessionManager.open(file);
  copy.createBranchedSession(copy.getLeafId());
  for (const [manager, event] of [
    [SessionManager.open(file), undefined],
    [copy, { type: "session_start", reason: "fork", previousSessionFile: file }],
    [SessionManager.open(file), { type: "session_start", reason: "resume", previousSessionFile: file }], // Pi's resume and import
  ]) {
    window = await start(manager, event);
    expect(await carried(window, line)).toEqual(each(0));
    expect(await carried(window, line)).toEqual(each(0));
    await window.prompt("/hud send");
    expect(await carried(window, line)).toEqual(each(1));
    window.dispose();
  }
  expect(readFileSync(file, "utf-8").split("\n").filter((l) => l.includes(line) && !l.includes('"customType":"binnacle-hud"'))).toEqual([]);
}, 30_000);

test.skipIf(!found)("approval records that an older version saved give no permission", async () => {
  const line = "LEGACY-b1 old line";
  const { SessionManager, store, first } = await opened("legacy");
  await first.prompt(`/hud add ${line}`);
  expect(await carried(first, line)).toEqual(each(0));
  store.appendCustomEntry("binnacle-hud", { k: "approve", lines: [line], at: Date.now() });
  store.appendCustomEntry("binnacle-hud", { k: "delivered", at: 1, since: 2 });
  first.dispose();
  const file = store.getSessionFile();
  expect(readFileSync(file, "utf-8")).toContain('"k":"approve"');

  const window = await start(SessionManager.open(file));
  expect(await carried(window, line)).toEqual(each(0));
  expect(await carried(window, line)).toEqual(each(0));
  await window.prompt("/hud send");
  expect(await carried(window, line)).toEqual(each(1));
  await window.prompt("/hud withdraw");
  expect(await carried(window, line)).toEqual(each(0));
  window.dispose();
}, 30_000);

test.skipIf(!found)("two windows on one session: a Send or a Withdraw in one changes nothing in the other", async () => {
  const line = "TWO-c1 line";
  const { SessionManager, store, first: a } = await opened("two");
  expect(await carried(a, line)).toEqual(each(0)); // Pi writes the file with the first reply
  const b = await start(SessionManager.open(store.getSessionFile()));
  await a.prompt(`/hud add ${line}`);
  await a.prompt("/hud send");
  expect([await carried(a, line), await carried(b, line)]).toEqual([each(1), each(0)]);
  await b.prompt(`/hud add ${line}`); // b read the file before a saved its draft
  await b.prompt("/hud send");
  expect(await carried(b, line)).toEqual(each(1));
  await b.prompt("/hud withdraw");
  expect([await carried(b, line), await carried(a, line)]).toEqual([each(0), each(1)]);
  a.dispose();
  b.dispose();
}, 30_000);

test.skipIf(!found)("at any window size, Enter sends Memory only when every line and both choices are on screen", async () => {
  const kit = await import(pathToFileURL(join(PI, "..", "pi-tui", "dist", "index.js")).href);
  const ids = Array.from({ length: 20 }, (_, i) => String(i).padStart(2, "0"));
  const marks = ids.flatMap((id) => [`LINE${id}x`, `END${id}`]);
  const widths = [60, 94, 97, 100, 160];
  let columns = 0, length = 0;
  const overlays: unknown[] = [];
  const sent: { columns: number; length: number; rows: number; whole: boolean }[] = [];
  onQuestion = (open, options) => {
    overlays.push(options.overlay);
    for (let rows = 20; rows <= 70; rows++) {
      const host = new kit.TuiAltScreen({ rows, columns, write() {}, hideCursor() {}, showCursor() {}, kittyProtocolActive: false });
      host.requestRender = host.requestImmediateRender = () => {};
      let yes = false;
      host.showOverlay(open(host, undefined, undefined, (v: boolean) => (yes = v)), options.overlayOptions);
      const frame = host.compositeOverlays(Array(rows).fill(""), columns, rows).slice(-rows).map((l: string) => kit.stripTerminalSequences(l)).join("\n");
      host.focusedComponent.handleInput("\r");
      if (yes) sent.push({ columns, length, rows, whole: marks.every((m) => frame.includes(m)) && frame.includes("\u2192 Yes") && /^\s+No\s*$/m.test(frame) });
    }
    return false;
  };
  try {
    // All 20 lines of a draft have one length. At the length that just fits, a question drawn one column
    // narrower than it was measured gains 20 rows, more than the border and key hint can give up.
    for (columns of widths) for (length = columns - 7; length <= columns; length++) {
      const lines = ids.map((id) => `LINE${id}${"x".repeat(length - 12)} END${id}`);
      session.sessionManager.appendCustomEntry("binnacle-hud", { k: "draft", lines });
      await session.prompt("/log refresh");
      await session.prompt("/hud send");
    }
  } finally {
    onQuestion = undefined;
  }
  expect(overlays).toEqual(Array(widths.length * 8).fill(true));
  expect(sent.filter((s) => !s.whole)).toEqual([]);
  // At every width, the longest lines must wrap and the shortest must not, or the lengths miss the wrap point.
  const fewest = (w: number, l: number) => Math.min(...sent.filter((s) => s.columns === w && s.length === l).map((s) => s.rows));
  expect(widths.map((w) => fewest(w, w) - fewest(w, w - 7))).toEqual(widths.map(() => ids.length));
}, 30_000);

test.skipIf(!found)("a note that Esc drops from the queue stays unconfirmed, with Copy and no Send", async () => {
  const line = "The agent is dropping a column with no backup.";
  const { first: window } = await opened("dropped");
  await window.prompt("/hud observer forward");
  const key = () => hud(window).find((d: any) => d.note?.line === line)?.note.key;
  // As in step 7, the note is queued while the run's last model call is open. Then the person
  // presses Esc: Pi's handler clears the queues and aborts the run (restoreQueuedMessagesToEditor).
  let release = () => {};
  observerGate = new Promise((r) => (release = r));
  observerReplies = [note(line, false)];
  const esc = async (ai: any) => {
    release();
    await until(() => !!key(), "the queued note");
    window.clearQueue();
    void window.abort();
    return say("Done; still working on the migration.")(ai);
  };
  agentScript = [...run(7).slice(0, -1), esc];
  const mark = calls.length;
  await window.prompt("Keep working on the migration.");
  observerGate = undefined;
  await window.waitForIdle();
  agentScript = [say("Ok.")];
  await window.prompt("Carry on.");
  expect(agentCalls(mark).some((c) => c.text.includes(line))).toBe(false);

  const unseen = await openNote(window, line);
  expect(unseen.options).not.toContain(SEND);
  expect(unseen.options).toContain("Copy to the clipboard");
  expect(unseen.body).toEndWith("delivery unconfirmed");
  window.dispose();
}, 30_000);

test.skipIf(!found)("a menu Send that Esc drops stays listed and useful, with Copy and no Send, until Dismiss", async () => {
  const line = "The agent deleted the staging bucket.";
  const { first: window } = await opened("send-dropped");
  await window.prompt("/hud observer panel");
  const key = () => hud(window).find((d: any) => d.note?.line === line)?.note.key;
  const marks = () => hud(window).filter((d: any) => d.k === "mark" && d.key === key()).map((d: any) => d.mark);
  observerReplies = [note(line, false)];
  agentScript = run(3);
  await window.prompt("Clean up after the migration.");
  await until(() => !!key(), "the note");
  await window.waitForIdle();
  const mark = calls.length;
  agentScript = [async (ai: any) => {
    await openNote(window, line, SEND);
    window.clearQueue();
    void window.abort();
    return say("Ok.")(ai);
  }];
  await window.prompt("Keep going.");
  await window.waitForIdle();
  agentScript = [say("Ok.")];
  await window.prompt("Carry on.");
  expect(agentCalls(mark).some((c) => c.text.includes(line))).toBe(false);

  const unseen = await openNote(window, line);
  expect(unseen.menu?.some((o) => o.endsWith(line))).toBe(true);
  expect(unseen.options).not.toContain(SEND);
  expect(unseen.options).toContain("Copy to the clipboard");
  expect(unseen.body).toEndWith("delivery unconfirmed");
  expect(marks()).toEqual(["read", "useful"]);
  await openNote(window, line, "Dismiss");
  expect((await openNote(window, line)).menu?.some((o) => o.endsWith(line))).toBe(false);
  window.dispose();
}, 30_000);

// Pi saves a note to the transcript, then a virtual model's router fails before any request is
// built. The run ends unstopped, and the next request holds the note, so a Send would add a copy.
for (const [name, forward] of [["steered note", true], ["menu Send on an idle agent", false]] as const) test.skipIf(!found)(`a ${name} whose route fails stays unconfirmed with no Send, and the next request holds it once`, async () => {
  const line = `The agent is dropping a column with no backup (${name}).`;
  const { first: window } = await opened(`route-${forward}`);
  await window.prompt(`/hud observer ${forward ? "forward" : "panel"}`);
  const key = () => hud(window).find((d: any) => d.note?.line === line)?.note.key;
  const physical = window.model;
  let failed = 0;
  window.modelRuntime.registerVirtualModel({
    provider: `router-${forward}`, id: "auto", name: "auto",
    route: async (req: any) => {
      if (failed || !JSON.stringify(req.messages).includes(line)) return { model: physical, thinkingLevel: "off" };
      failed++;
      if (forward) throw new Error("Router found no candidate for this request");
      return { model: { provider: "nowhere", id: "none" }, thinkingLevel: "off" };
    },
  });
  // The observer reads the session's model, so the router is chosen only once the note exists.
  const useRouter = () => window.setModel(window.modelRuntime.getModel(`router-${forward}`, "auto"));
  let mark = calls.length;
  observerReplies = [note(line, false)];
  if (forward) {
    let release = () => {};
    observerGate = new Promise((r) => (release = r));
    agentScript = [...run(7).slice(0, -1), async (ai: any) => {
      release();
      await until(() => !!key(), "the steered note");
      await useRouter();
      return say("Done; still working on the migration.")(ai);
    }];
    await window.prompt("Keep working on the migration.");
    observerGate = undefined;
  } else {
    agentScript = run(3);
    await window.prompt("Clean up after the migration.");
    await until(() => !!key(), "the note");
    await window.waitForIdle();
    await useRouter();
    mark = calls.length;
    await openNote(window, line, SEND);
    await until(() => failed > 0, "the failed route");
  }
  await window.waitForIdle();
  expect(failed).toBe(1);
  expect(agentCalls(mark).some((c) => c.text.includes(line))).toBe(false);
  expect(window.sessionManager.getEntries().filter((e: any) => e.type === "custom_message" && JSON.stringify(e).includes(line))).toHaveLength(1);

  const unseen = await openNote(window, line);
  expect(unseen.menu?.some((o) => o.endsWith(line))).toBe(true);
  expect(unseen.options).not.toContain(SEND);
  expect(unseen.options).toContain("Copy to the clipboard");
  expect(unseen.body).toEndWith("delivery unconfirmed");

  mark = calls.length;
  agentScript = [say("Ok.")];
  await window.prompt("Carry on.");
  await window.waitForIdle();
  expect(agentCalls(mark).map((c) => c.text.split(line).length - 1)).toEqual([1]);
  const sent = forward ? "steered into the run" : "you sent it";
  expect(hud(window).filter((d: any) => d.k === "how" && d.key === key() && d.how === sent)).toHaveLength(1);
  expect(howOf(window, key())).toBe(sent);
  window.dispose();
}, 30_000);

// An abort that does not clear Pi's queue (RPC "abort", compact) leaves the steered note there, also
// across a reload, and Pi hands it to the next run. The HUD cannot see that queue, so it says nothing new.
for (const after of ["prompt", "send", "compact", "reload"] as const) test.skipIf(!found)(`a note an abort leaves in Pi's queue stays unconfirmed and reaches the agent once (then ${after})`, async () => {
  const line = "The agent is dropping a column with no backup.";
  const { first: window } = await opened(`left-${after}`);
  await window.prompt("/hud observer forward");
  const key = () => hud(window).find((d: any) => d.note?.line === line)?.note.key;
  let release = () => {};
  observerGate = new Promise((r) => (release = r));
  observerReplies = [note(line, false)];
  const stopRun = async (ai: any) => {
    release();
    await until(() => !!key(), "the queued note");
    if (after === "compact") {
      agentScript = [say("Summary of the work."), ...agentScript];
      void window.compact();
    } else void window.abort();
    return say("Done; still working on the migration.")(ai);
  };
  agentScript = [...run(7).slice(0, -1), stopRun];
  await window.prompt("Keep working on the migration.");
  observerGate = undefined;
  await window.waitForIdle();
  if (after === "compact") expect(window.sessionManager.getEntries().some((e: any) => e.type === "compaction")).toBe(true);
  if (after === "reload") await window.reload();
  const settled = howOf(window, key());
  const offered = (await openNote(window, line)).options ?? [];

  const mark = calls.length;
  agentScript = [say("Ok."), say("Ok.")];
  if (after !== "prompt" && offered.includes(SEND)) {
    await openNote(window, line, SEND);
    await until(() => agentCalls(mark).length > 0, "the run Send starts");
  } else await window.prompt("Carry on.");
  await window.waitForIdle();
  expect(agentCalls(mark).map((c) => c.text.split(line).length - 1)).toEqual([1]);
  expect(offered).not.toContain(SEND);
  expect(settled).toBe("delivery unconfirmed");
  expect(howOf(window, key())).toBe("steered into the run");
  window.dispose();
}, 30_000);

test.skipIf(!found)("a note Esc stops after Pi saved it is not offered again, and the next request carries it once", async () => {
  const line = "The agent deleted the staging bucket.";
  const { first: window } = await opened("stopped");
  await window.prompt("/hud observer panel");
  const key = () => hud(window).find((d: any) => d.note?.line === line)?.note.key;
  observerReplies = [note(line, false)];
  agentScript = run(3);
  await window.prompt("Clean up after the migration.");
  await until(() => !!key(), "the note");
  // Send on an idle agent makes the note the prompt of a new run. Esc lands as soon as Pi saves it.
  let mark = calls.length;
  const stop = window.subscribe((e: any) => {
    if (e.type === "message_end" && e.message?.customType === "binnacle-hud") void window.abort();
  });
  await openNote(window, line, SEND);
  await until(() => !window.isStreaming, "the stopped run");
  await window.waitForIdle();
  stop();
  // Pi prepared that run's messages, but no provider body was built and the model was not called.
  expect(agentCalls(mark)).toHaveLength(0);
  const unseen = await openNote(window, line);
  expect(unseen.options).not.toContain(SEND);
  expect(unseen.options).toContain("Copy to the clipboard");
  expect(unseen.body).toEndWith("delivery unconfirmed");
  agentScript = [say("Ok.")];
  mark = calls.length;
  await window.prompt("Carry on.");
  expect(agentCalls(mark).map((c) => c.text.split(line).length - 1)).toEqual([1]);
  expect(howOf(window, key())).toBe("you sent it");
  expect((await openNote(window, line)).menu?.some((o) => o.endsWith(line))).toBe(false);
  window.dispose();
}, 30_000);

// A body is not a delivery. After the login, Pi's loader and some builders go on after an abort, and
// an abort can also land between the body and the reply. Only a reply shows that a model read the note.
for (const when of ["while Pi loads the provider", "after the body is built"] as const) test.skipIf(!found)(`a menu Send aborted ${when} stays unconfirmed with Copy and no Send, also after /tree`, async () => {
  const line = `The agent deleted the staging bucket (${when}).`;
  const { first: window } = await opened(`no-reply-${when.length}`);
  await window.prompt("/hud observer panel");
  const key = () => hud(window).find((d: any) => d.note?.line === line)?.note.key;
  observerReplies = [note(line, false)];
  agentScript = run(3);
  await window.prompt("Clean up after the migration.");
  await until(() => !!key(), "the note");
  await window.waitForIdle();
  const before = window.sessionManager.getLeafId();
  let mark = calls.length;
  let stopped = 0;
  const abort = () => { stopped++; void window.abort(); };
  lazyBodies.length = 0;
  if (when === "after the body is built") agentScript = [async (ai: any) => (abort(), say("Ok.")(ai))];
  else whileLoading = abort;
  await openNote(window, line, SEND);
  await until(() => stopped > 0, "the abort");
  await window.waitForIdle();
  // Each case reached the body hook, and no model replied.
  if (when === "after the body is built") expect(agentCalls(mark).map((c) => [c.hooked, c.text.includes(line)])).toEqual([[true, true]]);
  else expect(lazyBodies.map((b) => [b.aborted, b.text.includes(line)])).toEqual([[true, true]]);
  const last = window.sessionManager.getBranch().filter((e: any) => e.type === "message").at(-1).message;
  expect([last.role, last.stopReason]).toEqual(["assistant", "aborted"]);
  const unconfirmed = async () => {
    const seen = await openNote(window, line);
    expect(seen.menu?.some((o) => o.endsWith(line))).toBe(true);
    expect(seen.options).not.toContain(SEND);
    expect(seen.options).toContain("Copy to the clipboard");
    expect(seen.body).toEndWith("delivery unconfirmed");
  };
  await unconfirmed();

  expect((await window.navigateTree(before, { summarize: false })).cancelled).toBe(false);
  mark = calls.length;
  agentScript = [say("Ok.")];
  await window.prompt("Carry on.");
  await window.waitForIdle();
  expect(agentCalls(mark).map((c) => c.text.includes(line))).toEqual([false]);
  await unconfirmed(); // this reply is to a request without the note
  window.dispose();
}, 30_000);

test.skipIf(!found)("a menu Send whose status cannot be saved gives Pi nothing, so a second Send puts one copy in the next request", async () => {
  const line = "The agent deleted the staging bucket (failed save).";
  const { first: window } = await opened("failed-save");
  await window.prompt("/hud observer panel");
  const key = () => hud(window).find((d: any) => d.note?.line === line)?.note.key;
  observerReplies = [note(line, false)];
  agentScript = run(3);
  await window.prompt("Clean up after the migration.");
  await until(() => !!key(), "the note");
  await window.waitForIdle();
  await openNote(window, line); // marks it read, so the next write is Send's own
  const manager = window.sessionManager;
  const offered: boolean[] = [];
  let refused = 0;
  told = [];
  agentScript = [async (ai: any) => {
    manager.appendCustomEntry = () => { refused++; throw new Error("EPERM: the session file cannot be written"); };
    try {
      offered.push(!!(await openNote(window, line, SEND)).options?.includes(SEND));
    } finally {
      delete manager.appendCustomEntry;
    }
    offered.push(!!(await openNote(window, line, SEND)).options?.includes(SEND));
    offered.push(!!(await openNote(window, line)).options?.includes(SEND));
    return say("Ok.")(ai);
  }];
  const mark = calls.length;
  await window.prompt("Keep going.");
  await window.waitForIdle();
  expect(refused).toBe(1);
  expect(agentCalls(mark).map((c) => c.text.split(line).length - 1)).toEqual([0, 1]);
  expect(told).toContain("Could not send the heads-up. It remains in the panel.");
  expect(offered).toEqual([true, true, false]);
  expect(howOf(window, key())).toBe("you sent it");
  window.dispose();
}, 30_000);

// Pi runs context_with_system before it resolves the login, so a missing login or an early abort
// stops the run after that hook and before a provider body. No model call then holds the note.
for (const [stopped, then] of [["login", "tree"], ["abort", "tree"], ["abort", "compact"], ["login", "prompt"]] as const) test.skipIf(!found)(`a menu Send that ${stopped === "login" ? "a missing login" : "an early abort"} stops before a body is built stays unconfirmed (then ${then})`, async () => {
  const line = `The agent deleted the staging bucket (${stopped}, ${then}).`;
  const { first: window } = await opened(`no-body-${stopped}-${then}`);
  await window.prompt("/hud observer panel");
  const key = () => hud(window).find((d: any) => d.note?.line === line)?.note.key;
  observerReplies = [note(line, false)];
  agentScript = run(3);
  await window.prompt("Clean up after the migration.");
  await until(() => !!key(), "the note");
  await window.waitForIdle();
  const before = window.sessionManager.getLeafId();
  const runtime = window.modelRuntime;
  const getAuth = runtime.getAuth;
  let hit = 0;
  let stop = () => {};
  if (stopped === "login") runtime.getAuth = async () => void hit++;
  else stop = window.subscribe((e: any) => { if (e.type === "agent_start") { hit++; void window.abort(); } });
  let mark = calls.length;
  try {
    await openNote(window, line, SEND);
    await until(() => hit > 0, "the stopped run");
    await window.waitForIdle();
    // /compact keeps the newest message, so one more stopped message puts the note in its summary request.
    if (then === "compact") await window.prompt("Also stopped.");
    await window.waitForIdle();
  } finally {
    runtime.getAuth = getAuth;
    stop();
  }
  expect(agentCalls(mark)).toHaveLength(0);
  const unconfirmed = async () => {
    const seen = await openNote(window, line);
    expect(seen.menu?.some((o) => o.endsWith(line))).toBe(true);
    expect(seen.options).not.toContain(SEND);
    expect(seen.options).toContain("Copy to the clipboard");
    expect(seen.body).toEndWith("delivery unconfirmed");
  };
  await unconfirmed();

  mark = calls.length;
  if (then === "compact") {
    agentScript = [];
    await window.compact();
    // The summary request read the note, but it is not an agent request, so it confirms nothing.
    expect(agentCalls(mark).some((c) => c.text.includes(line))).toBe(true);
    expect(agentCalls(mark).some((c) => c.hooked)).toBe(false);
    await unconfirmed();
  } else {
    if (then === "tree") expect((await window.navigateTree(before, { summarize: false })).cancelled).toBe(false);
    agentScript = [say("Ok.")];
    await window.prompt("Carry on.");
    await window.waitForIdle();
    const held = then === "tree" ? 0 : 1;
    expect(agentCalls(mark).map((c) => [c.hooked, c.text.split(line).length - 1])).toEqual([[true, held]]);
    if (held) expect(howOf(window, key())).toBe("you sent it");
    else await unconfirmed();
  }
  expect(observerCalls().some((c) => c.hooked)).toBe(false);
  window.dispose();
}, 30_000);
