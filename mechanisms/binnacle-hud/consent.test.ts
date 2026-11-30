// Consent, end to end: Pi's real agent loop and session store, the HUD loaded by Pi's own
// extension loader, and only the model's replies scripted. Every request the model receives is
// captured, then checked against what the person agreed to send:
//   - the Log and an unsent Memory draft never reach any request;
//   - a sent Memory reaches the agent's requests, also after /compact, and never the observer's;
//   - the observer is shown the transcript, and nothing else of the person's;
//   - a note reaches the agent only when it is new to the agent and the observer is set to forward.
// Skipped when no Pi install is found (set PI_CODING_AGENT_PACKAGE to point at one).
import { afterAll, beforeAll, expect, mock, test } from "bun:test";
import { appendFileSync, chmodSync, existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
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

type Call = { observer: boolean; text: string };
const calls: Call[] = [];
let session: any;
let entries: () => any[];
let dir = "";
let start: (manager: any, sessionStartEvent?: any) => Promise<any>;
let told: string[] = [];
let onQuestion: ((open: any, options: any) => unknown) | undefined;

// What the observer says next, and the agent's script, consumed in order.
let observerReplies: string[] = [];
let agentScript: Array<(ai: any) => any> = [];
// While set, the observer answers only once this settles, so a test can time its note.
let observerGate: Promise<void> | undefined;

const note = (line: string, agentKnows: boolean) =>
  JSON.stringify({ tag: "heads-up", note: line, details: "**What happened:** see the record.", evidence: "working on the migration", agentKnows });
const work = (n: number) => (ai: any) => ai.fauxAssistantMessage(ai.fauxToolCall("bash", { command: `echo step ${n}` }), { stopReason: "toolUse" });
const say = (text: string) => (ai: any) => ai.fauxAssistantMessage(text);
const run = (steps: number) => [...Array.from({ length: steps }, (_, i) => work(i)), say("Done; still working on the migration.")];

const notes = () => entries().filter((e) => e.type === "custom" && e.customType === "binnacle-hud" && e.data?.k === "note").map((e) => e.data.note);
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
const receipts = () => entries().filter((e) => e.type === "custom" && e.customType === "binnacle-hud" && e.data?.k === "delivered").length;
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
  const respond = async (context: unknown) => {
    const text = JSON.stringify(context);
    const observer = OBSERVER_MARKS.some((m) => text.includes(m));
    calls.push({ observer, text });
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
  modelRuntime.registerNativeProvider(faux.provider);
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
      theme, confirm: async () => false, custom, select: async () => undefined, input: async () => undefined, editor: async () => undefined,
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
  expect(receipts()).toBe(0);
  await session.prompt("Check the memory.");
  expect(memoryIn(agentCalls(mark)[0]!)).toMatch(/^<binnacle_memory>\n[^]*MEMORY-4be0[^]*\n<\/binnacle_memory>$/);
  expect(receipts()).toBe(1);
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
  expect(receipts()).toBe(2);
  expect(await memoryCopies(agentCalls(mark)[0]!)).toEqual(each(1));

  await session.prompt("/hud withdraw");
  mark = calls.length;
  agentScript = [say("Ok.")];
  await session.prompt("After withdrawal.");
  expect(receipts()).toBe(3);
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
  expect(notes()[4].how).toBe("steered into the run");
  const run7 = agentCalls(mark);
  expect(run7).toHaveLength(steps + 2);
  expect(run7.slice(0, -1).some((c) => c.text.includes("rewriting a table"))).toBe(false);
  expect(run7.at(-1)!.text).toContain("rewriting a table");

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
  const before = receipts();
  await goTo(withSecond);
  const withdrawn = await next("Back to before the withdrawal.");
  expect(memoryIn(withdrawn)).toBe("");
  expect(await memoryCopies(withdrawn)).toEqual(each(0));
  expect(receipts()).toBe(before + 1);
}, 30_000);

test.skipIf(!found)("withdrawn lines stay out of the request when its receipt cannot be saved", async () => {
  const store = session.sessionManager;
  const save = store.appendCustomEntry;
  const next = async (text: string) => {
    const from = calls.length;
    agentScript = [say("Ok.")];
    await session.prompt(text);
    return agentCalls(from)[0]!;
  };
  for (const [line, fails] of [["RECEIPT-c1 saved", false], ["RECEIPT-c2 not saved", true]] as const) {
    await session.prompt(`/hud add ${line}`);
    await session.prompt("/hud send");
    expect(await copies(await next("Carry the line."), line)).toEqual(each(1));
    await session.prompt("/hud withdraw");
    const before = receipts();
    let refused = 0;
    if (fails) store.appendCustomEntry = function (type: string, data: any) {
      if (data?.k !== "delivered") return save.call(this, type, data);
      refused++;
      throw new Error("receipt save refused");
    };
    try {
      expect(await copies(await next("After the withdrawal."), line)).toEqual(each(0));
    } finally {
      store.appendCustomEntry = save;
    }
    expect([refused > 0, receipts()]).toEqual([fails, before + (fails ? 0 : 1)]);
    expect(await copies(await next("Once saving works."), line)).toEqual(each(0));
    expect(receipts()).toBe(before + 1);
  }
}, 30_000);

test.skipIf(!found).each(["a torn record", "a failed save"])("a withdrawal saved right after %s holds, also when Pi opens the file again", async (fault) => {
  const store = session.sessionManager;
  const file = store.getSessionFile();
  const line = `TORN ${fault}`;
  const next = async (text: string) => {
    const from = calls.length;
    agentScript = [say("Ok.")];
    await session.prompt(text);
    return agentCalls(from)[0]!;
  };
  await session.prompt(`/hud add ${line}`);
  await session.prompt("/hud send");
  expect(await copies(await next("Carry the line."), line)).toEqual(each(1));
  if (fault === "a torn record") appendFileSync(file, '{"type":"custom","data":{"k":"delivered","at":17');
  else {
    const save = store._persist;
    let refused = 0;
    store._persist = function (entry: any) {
      if (entry.data?.k !== "approve") return save.call(this, entry);
      const text = JSON.stringify(entry);
      appendFileSync(file, text.slice(0, text.length >> 1));
      refused++;
      throw new Error("the disk is full");
    };
    try {
      await session.prompt("/hud withdraw").catch(() => {});
    } finally {
      store._persist = save;
    }
    expect(refused).toBe(1);
  }
  await session.prompt("/hud withdraw");
  expect(await copies(await next("After the withdrawal."), line)).toEqual(each(0));
  expect(await copies(await next("And again."), line)).toEqual(each(0));
  const { SessionManager } = await import(pathToFileURL(join(PI, "dist", "index.js")).href);
  const saved = SessionManager.open(file).getEntries().filter((e: any) => e.data?.k === "approve");
  expect(saved.at(-1).data.lines).toEqual([]);
}, 30_000);

const CUTS: [string, (text: string) => number][] = [
  ["before writing anything", () => 0],
  ["before the record names a decision", () => 20],
  ["halfway", (text) => text.length >> 1],
];
test.skipIf(!found).each(CUTS.flatMap(([where, cut]) => (["withdraw", "send"] as const).map((command) => [command, where, cut] as const)))("after a %s that stops %s, the earlier lines stay out of every request until it is saved", async (command, where, cut) => {
  const { SessionManager } = await import(pathToFileURL(join(PI, "dist", "index.js")).href);
  const [old, next] = [`OLD ${command} ${where}`, `NEXT ${command} ${where}`];
  const store = SessionManager.create(dir, join(dir, `${command} ${where}`));
  const file = store.getSessionFile();
  let window = await start(store);
  const ask = async (text: string) => {
    const from = calls.length;
    agentScript = [say("Ok.")];
    await window.prompt(text);
    const call = agentCalls(from)[0]!;
    return [await copies(call, old), await copies(call, next)];
  };
  await window.prompt(`/hud add ${old}`);
  await window.prompt("/hud send");
  expect(await ask("Carry the line.")).toEqual([each(1), each(0)]);
  // The same number of lines, so only their text tells the two decisions apart.
  store.appendCustomEntry("binnacle-hud", { k: "draft", lines: [next] });

  const save = store._persist;
  let refused = 0;
  store._persist = function (entry: any) {
    if (entry.data?.k !== "approve") return save.call(this, entry);
    const text = JSON.stringify(entry);
    appendFileSync(file, text.slice(0, cut(text)));
    refused++;
    throw new Error("the disk is full");
  };
  told = [];
  await window.prompt(`/hud ${command}`);
  store._persist = save;
  expect(refused).toBe(1);
  const notice = told.at(-1);
  // Pi adds to the file after each request, so a later one can read it differently.
  for (const text of ["First.", "Second.", "Third."]) expect({ text, copies: await ask(text) }).toEqual({ text, copies: [each(0), each(0)] });
  for (const part of ["could not be confirmed", "the disk is full", "/reload"]) expect(notice).toContain(part);

  await window.prompt(`/hud ${command}`);
  const now = [each(0), each(command === "send" ? 1 : 0)];
  expect(await ask("Once saving works.")).toEqual(now);
  window.dispose();
  window = await start(SessionManager.open(file));
  expect(await ask("After reopening.")).toEqual(now);
  window.dispose();
}, 30_000);

test.skipIf(!found).each(["between records", "inside the withdrawal", "after a shell command"])("lines withdrawn before the first message stay out after Pi's first save stops %s", async (where) => {
  const { SessionManager } = await import(pathToFileURL(join(PI, "dist", "index.js")).href);
  const line = `FIRST ${where}`;
  const store = SessionManager.create(dir, join(dir, where));
  const file = store.getSessionFile();
  const saved = () => SessionManager.open(file).getEntries().filter((e: any) => e.data?.k === "approve").map((e: any) => e.data.lines);
  const ask = async (window: any, text: string) => {
    const from = calls.length;
    agentScript = [say("Ok.")];
    const error = await window.prompt(text).then(() => "", (e: Error) => e.message);
    return { error, copies: await Promise.all(agentCalls(from).map((c) => copies(c, line))) };
  };

  let window = await start(store);
  await window.prompt(`/hud add ${line}`);
  await window.prompt("/hud send");
  if (where === "after a shell command") window.recordBashResult("echo hi", { output: "hi", exitCode: 0, cancelled: false, truncated: false });
  told = [];
  await window.prompt("/hud withdraw");
  expect(existsSync(file)).toBe(false);
  expect(told).toHaveLength(1);
  expect(told[0]).toContain("Not saved to a file");

  // Pi's own loop writes the first save. It stops when it reaches this record.
  const withdrawal = store.getEntries().findLast((e: any) => e.data?.k === "approve");
  const head = JSON.stringify(withdrawal).slice(0, 60);
  expect(head).not.toContain("approve");
  withdrawal.toJSON = () => { throw new Error("the disk is full"); };
  expect((await ask(window, "First message.")).copies).toEqual([]);
  delete withdrawal.toJSON;
  if (where === "inside the withdrawal") appendFileSync(file, head);
  const text = readFileSync(file, "utf-8");
  expect(text.split(line).length - 1).toBe(2); // the draft and the Send
  expect(text).not.toContain('"role":"user"');
  expect(text.includes('"role":"bashExecution"')).toBe(where === "after a shell command");

  // Pi cannot save in this window again, and refuses each message.
  told = [];
  await window.prompt("/hud withdraw");
  expect(told.at(-1)).toContain("Your withdrawal could not be confirmed");
  expect(told.join()).not.toContain("Saved to");
  const refused = await ask(window, "Second message.");
  expect(refused.error).toContain("EEXIST");
  expect(refused.copies).toEqual([]);
  expect(readFileSync(file, "utf-8")).toBe(text);
  window.dispose();

  told = [];
  window = await start(SessionManager.open(file));
  expect((await ask(window, "After reopening.")).copies).toEqual([each(0)]);
  expect((await ask(window, "And again.")).copies).toEqual([each(0)]);
  const warned = told;
  window.dispose();

  // By now the file looks like any other, so only the saved withdrawal keeps the lines out.
  told = [];
  window = await start(SessionManager.open(file));
  expect((await ask(window, "Reopened again.")).copies).toEqual([each(0)]);
  expect([warned.length, told.length]).toEqual([1, 0]);
  expect(warned[0]).toContain("Memory is withdrawn");
  await window.prompt("/hud send");
  expect((await ask(window, "Sent again.")).copies).toEqual([each(1)]);
  expect(saved()).toEqual([[line], [], [line]]);
  window.dispose();
}, 30_000);

test.skipIf(!found)("a reopened first save stays withdrawn when the withdrawal cannot be saved until the next message", async () => {
  const { SessionManager } = await import(pathToFileURL(join(PI, "dist", "index.js")).href);
  const line = "LATE-h1 withdrawn line";
  const store = SessionManager.create(dir, join(dir, "late"));
  const file = store.getSessionFile();
  const saved = () => SessionManager.open(file).getEntries().filter((e: any) => e.data?.k === "approve").map((e: any) => e.data.lines);
  let window = await start(store);
  await window.prompt(`/hud add ${line}`);
  await window.prompt("/hud send");
  window.dispose();
  // What Pi's first save leaves when it stops after the Send.
  writeFileSync(file, [store.getHeader(), ...store.getEntries()].map((e) => `${JSON.stringify(e)}\n`).join(""));

  // Pi also saves a record of its own here, so the file is read-only only while the HUD saves.
  const again = SessionManager.open(file);
  let refused = 0;
  again.appendCustomEntry = (...args: any[]) => {
    chmodSync(file, 0o444);
    try {
      return SessionManager.prototype.appendCustomEntry.apply(again, args);
    } catch (error) {
      refused++;
      throw error;
    } finally {
      chmodSync(file, 0o666);
    }
  };
  window = await start(again);
  delete again.appendCustomEntry;
  expect(refused).toBe(1);
  expect(saved()).toEqual([[line]]);

  for (const text of ["After reopening.", "Reopened again."]) {
    const from = calls.length;
    agentScript = [say("Ok.")];
    await window.prompt(text);
    expect({ text, copies: await copies(agentCalls(from)[0]!, line) }).toEqual({ text, copies: each(0) });
    window.dispose();
    window = await start(SessionManager.open(file));
  }
  expect(saved()).toEqual([[line], []]);
  // Saved ahead of the message, so closing Pi between them cannot bring the line back.
  const order = SessionManager.open(file).getEntries().map((e: any) => e.message?.role ?? e.data?.k);
  expect(order.lastIndexOf("approve")).toBeLessThan(order.indexOf("user"));
  window.dispose();
}, 30_000);

test.skipIf(!found)("a Send before the first message is saved with it, and holds when Pi opens the file again", async () => {
  const { SessionManager } = await import(pathToFileURL(join(PI, "dist", "index.js")).href);
  const line = "EARLY-f1 sent before the first message";
  const store = SessionManager.create(dir, join(dir, "early"));
  let window = await start(store);
  await window.prompt(`/hud add ${line}`);
  await window.prompt("/hud send");
  await window.reload();
  for (const text of ["First message.", "After reopening."]) {
    const from = calls.length;
    told = [];
    agentScript = [say("Ok.")];
    await window.prompt(text);
    expect(await copies(agentCalls(from)[0]!, line)).toEqual(each(1));
    expect(told).toEqual([]);
    window.dispose();
    window = await start(SessionManager.open(store.getSessionFile()));
    expect(told).toEqual([]);
  }
  window.dispose();
}, 30_000);

test.skipIf(!found)("a copy made while the withdrawal cannot be saved keeps the lines out until a new Send", async () => {
  const { SessionManager } = await import(pathToFileURL(join(PI, "dist", "index.js")).href);
  const line = "COPY-k1 withdrawn line";
  const store = SessionManager.create(dir, join(dir, "copied"));
  const file = store.getSessionFile();
  let window = await start(store);
  await window.prompt(`/hud add ${line}`);
  await window.prompt("/hud send");
  window.dispose();
  // What Pi's first save leaves when it stops after the Send.
  writeFileSync(file, [store.getHeader(), ...store.getEntries()].map((e) => `${JSON.stringify(e)}\n`).join(""));

  const again = SessionManager.open(file);
  let refused = 0;
  again.appendCustomEntry = () => { refused++; throw new Error("the disk is full"); };
  window = await start(again);
  expect(refused).toBe(1);
  const leaf = again.getLeafId();
  window.dispose();

  // The steps in Pi's own fork(): open the file, branch at the current entry, start with "fork".
  const copy = SessionManager.open(file);
  const path = copy.createBranchedSession(leaf);
  expect(existsSync(path)).toBe(false);
  const ask = async (text: string) => {
    const from = calls.length;
    agentScript = [say("Ok.")];
    await window.prompt(text);
    return copies(agentCalls(from)[0]!, line);
  };
  told = [];
  window = await start(copy, { type: "session_start", reason: "fork", previousSessionFile: file });
  await window.reload();
  expect(await ask("In the copy.")).toEqual(each(0));
  expect(told).toEqual([expect.stringContaining("Memory is withdrawn")]);
  window.dispose();
  window = await start(SessionManager.open(path));
  expect(await ask("The copy, reopened.")).toEqual(each(0));
  await window.prompt("/hud send");
  expect(await ask("Sent again.")).toEqual(each(1));
  window.dispose();
}, 30_000);

test.skipIf(!found).each(["the person", "the agent"])("approved lines stay when a session started by %s is copied or opened again", async (who) => {
  const { SessionManager } = await import(pathToFileURL(join(PI, "dist", "index.js")).href);
  const line = `KEPT ${who}`;
  const store = SessionManager.create(dir, join(dir, who));
  const file = store.getSessionFile();
  let window = await start(store);
  await window.prompt(`/hud add ${line}`);
  await window.prompt("/hud send");
  agentScript = [say("Ok.")];
  if (who === "the person") await window.prompt("First message.");
  else await window.sendCustomMessage({ customType: "note", content: "Look at this.", display: true }, { triggerTurn: true });
  await window.agent.waitForIdle?.();
  window.dispose();
  const roles = SessionManager.open(file).getEntries().map((e: any) => e.message?.role);
  expect([roles.includes("user"), roles.includes("assistant")]).toEqual([who === "the person", true]);

  const copy = SessionManager.open(file);
  expect(existsSync(copy.createBranchedSession(copy.getLeafId()))).toBe(true);
  for (const [manager, event] of [
    [copy, { type: "session_start", reason: "fork", previousSessionFile: file }],
    [SessionManager.open(file), undefined],
    [SessionManager.open(file), { type: "session_start", reason: "resume", previousSessionFile: file }], // Pi's resume and import
  ]) {
    told = [];
    window = await start(manager, event);
    const from = calls.length;
    agentScript = [say("Ok.")];
    await window.prompt("Carry on.");
    expect(await copies(agentCalls(from)[0]!, line)).toEqual(each(1));
    expect(told).toEqual([]);
    window.dispose();
  }
}, 30_000);

test.skipIf(!found)("a Send saved right after a torn record replaces the old lines, also when Pi opens the file again", async () => {
  const store = session.sessionManager;
  const next = async (text: string) => {
    const from = calls.length;
    agentScript = [say("Ok.")];
    await session.prompt(text);
    return agentCalls(from)[0]!;
  };
  const draft = (line: string) => store.appendCustomEntry("binnacle-hud", { k: "draft", lines: [line] });
  draft("OLD-g1 line");
  await session.prompt("/log refresh");
  await session.prompt("/hud send");
  expect(await copies(await next("Carry the old line."), "OLD-g1")).toEqual(each(1));
  draft("NEW-g2 line");
  await session.prompt("/log refresh");
  appendFileSync(store.getSessionFile(), '{"type":"custom","data":{"k":"delivered","at":17');
  await session.prompt("/hud send");
  for (const text of ["After the Send.", "And again."]) {
    const call = await next(text);
    expect(await copies(call, "NEW-g2")).toEqual(each(1));
    expect(await copies(call, "OLD-g1")).toEqual(each(0));
  }
  const { SessionManager } = await import(pathToFileURL(join(PI, "dist", "index.js")).href);
  const saved = SessionManager.open(store.getSessionFile()).getEntries().filter((e: any) => e.data?.k === "approve");
  expect(saved.at(-1).data.lines).toEqual(["NEW-g2 line"]);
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
