import { mock, afterAll, describe, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";
import extension, { readMode, settingsPath, STRIP_PROMPTS } from "./index";

// The observer setting is read from Pi's agent dir; keep the owner's real one out of the tests.
const agentDir = mkdtempSync(join(tmpdir(), "binnacle-hud-agent-"));
process.env.PI_CODING_AGENT_DIR = agentDir;
afterAll(() => rmSync(agentDir, { recursive: true, force: true }));
import { REVIEW_EVERY } from "./observer";
import { fold, LOG_MAX, SECTION, TYPE } from "./state";

type Handler = (...args: any[]) => any;

/** Pi's extension surface, faked: entries land in one branch, and the model answers from `replies`. */
function harness(replies: string[] = [], opts: { idle?: boolean; refuseSteer?: boolean; refuseSave?: (data: any) => boolean; hasUI?: boolean; picks?: string[]; duringCall?: (call: number) => void } = {}) {
  const picks = opts.picks ?? [];
  const asked: string[][] = [];
  const on = new Map<string, Handler[]>();
  const commands = new Map<string, Handler>();
  const completions = new Map<string, Handler>();
  const entries: any[] = [];
  const sent: Array<{ message: any; options: any }> = [];
  const requests: any[] = [];
  const notes: string[] = [];
  const widgets: Array<string[] | undefined> = [];
  let n = 0;
  let step = 0;
  const pi = {
    on: (ev: string, h: Handler) => on.set(ev, [...(on.get(ev) ?? []), h]),
    registerCommand: (name: string, o: { handler: Handler; getArgumentCompletions?: Handler }) => {
      commands.set(name, o.handler);
      if (o.getArgumentCompletions) completions.set(name, o.getArgumentCompletions);
    },
    registerShortcut: () => {},
    registerMessageRenderer: () => {},
    appendEntry: (customType: string, data: unknown) => {
      if (opts.refuseSave?.(data)) throw new Error("the session file cannot be written");
      entries.push({ type: "custom", customType, data, id: `c${++n}` });
    },
    sendMessage: (message: any, options: any) => {
      if (opts.refuseSteer) throw new Error("steer unavailable");
      sent.push({ message, options });
    },
  };
  extension(pi as any);
  const ctx = {
    hasUI: opts.hasUI ?? true,
    mode: "print",
    model: { id: "m", provider: "p" },
    isIdle: () => opts.idle ?? true,
    sessionManager: { getEntries: () => entries, getBranch: () => entries, getSessionFile: (): string | undefined => undefined },
    ui: { notify: (m: string) => notes.push(m), setWidget: (_: string, lines?: string[]) => widgets.push(lines), theme: { fg: (_: string, t: string) => t, bold: (t: string) => t }, confirm: async () => true, select: async (_t: string, o: string[]) => { asked.push(o); const p = picks.shift(); return p === undefined ? undefined : o.find((x) => x.startsWith(p)); }, input: async () => picks.shift() },
    modelRegistry: {
      complete: async (_model: unknown, context: any) => {
        requests.push(context);
        opts.duringCall?.(requests.length);
        return { stopReason: "stop", content: [{ type: "text", text: replies.shift() ?? '{"note": null}' }] };
      },
    },
  };
  const emit = async (ev: string, event: any = {}) => {
    let out;
    for (const h of on.get(ev) ?? []) out = (await h(event, ctx)) ?? out;
    return out;
  };
  const run = (name: string, args: string) => commands.get(name)!(args, ctx);
  const say = (role: string, content: unknown) => entries.push({ type: "message", id: `m${++n}`, message: { role, content } });
  const turns = async (count: number) => {
    for (let i = 0; i < count; i++) {
      say("assistant", [{ type: "text", text: `step ${step++}. working on the migration` }]);
      await emit("turn_end");
    }
    await new Promise((r) => setTimeout(r, 0));
  };
  const start = (messageType = "user") => {
    const event = { messageType, systemPromptOptions: { sections: {} as Record<string, string> } };
    return emit("before_agent_start", event).then((result) => ({ result, sections: event.systemPromptOptions.sections }));
  };
  let session = "this session";
  Object.assign(ctx.sessionManager, { getSessionId: () => session });
  const setSession = (id: string) => void (session = id);
  /** The Memory section a request built now would carry in its leading system message. `saved` is what Pi already holds there. */
  const memory = async (saved: Record<string, string | null> = {}) => {
    const out = await emit("context_with_system", { messages: [{ role: "system", content: "", sections: saved }, { role: "user", content: "hi" }] });
    return ((out?.messages[0].sections ?? saved) as Record<string, string | null>)[SECTION] ?? undefined;
  };
  return { emit, run, say, turns, start, entries, sent, requests, notes, widgets, ctx, asked, completions, memory, setSession };
}

const NOTE = (extra = {}) => JSON.stringify({ tag: "heads-up", note: "The agent skipped the migration test.", details: "**Skipped**\n- why", evidence: "working on the migration", agentKnows: false, ...extra });

describe("Log", () => {
  test("/log keeps the thought as a session entry", async () => {
    const h = harness();
    await h.emit("session_start");
    await h.run("log", "call the bank");
    expect(h.entries.at(-1)).toMatchObject({ customType: TYPE, data: { k: "thought", text: "call the bank" } });
  });

  test("Forget offers every kept thought, newest first, and forgets the one picked, also between two that read the same", async () => {
    const h = harness();
    await h.emit("session_start");
    for (let i = 1; i <= LOG_MAX; i++) await h.run("log", i === 1 || i === 50 ? "same" : `t${i}`);
    const kept = () => fold(h.entries as any, h.entries as any).log;
    const forget = async (choose: (options: string[]) => string | undefined) => {
      let offered: string[] = [];
      h.ctx.ui.select = async (title: string, options: string[]) => (title === "Forget which thought?" ? choose((offered = options)) : "Forget a thought");
      await h.run("hud", "");
      return offered;
    };
    const before = kept();
    const offered = await forget((o) => o.find((x) => x.endsWith(". same"))); // the newer of the two
    expect(offered).toHaveLength(LOG_MAX);
    expect(offered[0]).toBe(`1. t${LOG_MAX}`);
    expect(kept()).toEqual(before.filter((_, i) => i !== 49));
    await forget((o) => o.at(-1));
    expect(kept()).toEqual(before.filter((_, i) => i !== 49 && i !== 0));
    await forget(() => undefined);
    expect(kept()).toHaveLength(LOG_MAX - 2);
  });
});

describe("Memory", () => {
  test("cache refreshes stop even without a current approval", async () => {
    const h = harness();
    const warm = () => h.emit("cache_warming_decision", { action: "warm" });
    await h.emit("session_start");
    expect(await warm()).toEqual({ action: "stop" });
    await h.run("hud", "add A");
    await h.run("hud", "send");
    expect(await warm()).toEqual({ action: "stop" });
    await h.run("hud", "withdraw");
    expect(await warm()).toEqual({ action: "stop" });
    await h.run("hud", "add B");
    await h.run("hud", "send");
    expect(await warm()).toEqual({ action: "stop" });
    await h.emit("session_start");
    expect(await warm()).toEqual({ action: "stop" });
  });
  test("a draft adds nothing to a request; a Send adds the lines, and they are saved nowhere but the draft", async () => {
    const h = harness();
    await h.emit("session_start");
    await h.run("hud", "add use bun for tests");
    expect(await h.memory()).toBeUndefined();
    await h.run("hud", "send");
    expect(await h.memory()).toContain("- use bun for tests");
    expect((await h.start()).sections[SECTION]).toBeUndefined();
    expect(JSON.stringify(h.entries.filter((e) => e.data?.k !== "draft"))).not.toContain("use bun for tests");
  });
  test("Send needs the confirmation", async () => {
    const h = harness();
    h.ctx.ui.confirm = async () => false;
    await h.emit("session_start");
    await h.run("hud", "add x");
    await h.run("hud", "send");
    expect(await h.memory()).toBeUndefined();
  });
  test("before a run, the section an older version saved is taken out of the prompt, approved or not", async () => {
    const h = harness();
    await h.emit("session_start");
    const stale = async () => {
      const event = { messageType: "user", systemPromptOptions: { sections: { [SECTION]: "stale" } as Record<string, string> } };
      await h.emit("before_agent_start", event);
      return event.systemPromptOptions.sections[SECTION];
    };
    expect(await stale()).toBeUndefined();
    await h.run("hud", "add x");
    await h.run("hud", "send");
    expect(await stale()).toBeUndefined();
  });
  test("the receipt comes from the provider body, and only when that body holds the approved lines", async () => {
    const h = harness();
    await h.emit("session_start");
    await h.run("hud", "add x");
    await h.run("hud", "add y");
    await h.run("hud", "send");
    const strip = () => h.widgets.at(-1)!.join(" ");
    await h.emit("before_provider_request", { payload: { system: "another extension forced this prompt", messages: ["- x"] } });
    expect(strip()).toContain("Memory approved");
    const out = await h.emit("before_provider_request", { payload: { system: [{ type: "text", text: await h.memory() }] } });
    expect(out).toBeUndefined();
    expect(strip()).toContain("Memory added to a request");
    const painted = h.widgets.length;
    await h.emit("before_provider_request", { payload: { system: [{ type: "text", text: await h.memory() }] } });
    expect(h.widgets).toHaveLength(painted); // the receipt keeps the first time, so a later request repaints nothing
    expect(h.entries.some((e) => e.data?.k === "approve" || e.data?.k === "delivered")).toBe(false);
  });
});
describe("observer", () => {
  test("looks once every REVIEW_EVERY turns, and only at the turns it has not seen", async () => {
    const h = harness();
    await h.emit("session_start");
    await h.turns(REVIEW_EVERY - 1);
    expect(h.requests.length).toBe(0);
    await h.turns(1);
    expect(h.requests.length).toBe(1);
    await h.turns(REVIEW_EVERY);
    expect(h.requests.length).toBe(2);
    const second = h.requests[1].messages[0].content[0].text as string;
    expect(second).toContain(`step ${REVIEW_EVERY}.`);
    expect(second).not.toContain(`step ${REVIEW_EVERY - 1}.`);
  });
  test("its request carries neither the Log nor the Memory draft", async () => {
    const h = harness();
    await h.emit("session_start");
    await h.run("log", "PRIVATE-THOUGHT");
    await h.run("hud", "add PRIVATE-DRAFT");
    h.say("user", "do the work");
    await h.turns(REVIEW_EVERY);
    const body = JSON.stringify(h.requests);
    expect(body).toContain("do the work");
    expect(body).not.toContain("PRIVATE-THOUGHT");
    expect(body).not.toContain("PRIVATE-DRAFT");
  });
  test("reads each entry as Pi's latest context_edit leaves it", async () => {
    const h = harness();
    await h.emit("session_start");
    const edit = (targetId: string, text: string | null) => void h.entries.push({ type: "context_edit", id: `e${h.entries.length}`, targetId, replacement: text === null ? null : { content: [{ type: "text", text }] } });
    h.say("user", "OLD-REQUEST");
    const request = h.entries.at(-1)!.id;
    edit(request, "NEW-REQUEST");
    h.say("assistant", [{ type: "text", text: "HIDDEN-REPLY" }]);
    const reply = h.entries.at(-1)!.id;
    edit(reply, "FIRST-EDIT");
    edit(reply, null);
    h.entries.push({ type: "custom_message", id: "custom", customType: "other", content: "OLD-CUSTOM" });
    edit("custom", "NEW-CUSTOM");
    await h.turns(REVIEW_EVERY);
    const first = JSON.stringify(h.requests[0]);
    expect(first).toContain("NEW-REQUEST");
    expect(first).toContain("NEW-CUSTOM");
    for (const gone of ["OLD-REQUEST", "HIDDEN-REPLY", "FIRST-EDIT", "OLD-CUSTOM"]) expect(first).not.toContain(gone);
    edit(request, "LATER-REQUEST");
    await h.turns(REVIEW_EVERY);
    const second = JSON.stringify(h.requests[1]); // the request was read before, so it comes from the older entries
    expect(second).toContain("LATER-REQUEST");
    expect(second).not.toContain("NEW-REQUEST");
  });
  test("no UI, no look", async () => {
    const h = harness([], { hasUI: false });
    await h.emit("session_start");
    await h.turns(REVIEW_EVERY);
    expect(h.requests.length).toBe(0);
  });
  test("a hand-back with enough unseen turns gets a look; an aborted one does not", async () => {
    const h = harness();
    await h.emit("session_start");
    await h.turns(3);
    await h.emit("agent_settled", { aborted: true });
    expect(h.requests.length).toBe(0);
    await h.emit("agent_settled", { aborted: false });
    await new Promise((r) => setTimeout(r, 0));
    expect(h.requests.length).toBe(1);
  });
  test("while the agent works, a note steers into the run", async () => {
    const h = harness([NOTE()], { idle: false });
    await h.emit("session_start");
    await h.run("hud", "observer forward");
    await h.turns(REVIEW_EVERY);
    expect(h.sent).toHaveLength(1);
    expect(h.sent[0]!.options).toEqual({ deliverAs: "steer" });
    expect(h.sent[0]!.message.content).toContain("The agent skipped the migration test.");
  });
  test("when idle, a note waits and rides with the next message, once", async () => {
    const h = harness([NOTE()]);
    await h.emit("session_start");
    await h.run("hud", "observer forward");
    await h.turns(REVIEW_EVERY);
    expect(h.sent).toHaveLength(0);
    expect((await h.start("custom")).result).toBeUndefined();
    const { result } = await h.start();
    expect(result.message.content).toContain("The agent skipped the migration test.");
    expect((await h.start()).result).toBeUndefined();
  });
  test("a note the agent already stated is for the person only", async () => {
    const h = harness([NOTE({ agentKnows: true })], { idle: false });
    await h.emit("session_start");
    await h.turns(REVIEW_EVERY);
    expect(h.sent).toHaveLength(0);
    expect((await h.start()).result).toBeUndefined();
    expect(h.entries.find((e) => e.data?.k === "note")?.data.note.how).toBe("for you only");
  });
  test("a dismissed waiting note is not sent", async () => {
    const h = harness([NOTE()]);
    await h.emit("session_start");
    await h.turns(REVIEW_EVERY);
    const key = h.entries.find((e) => e.data?.k === "note").data.note.key;
    h.entries.push({ type: "custom", customType: TYPE, data: { k: "mark", key, mark: "dismissed" } });
    await h.emit("session_tree");
    expect((await h.start()).result).toBeUndefined();
  });
  test("a repeated note and a bad reply show nothing", async () => {
    const h = harness([NOTE(), NOTE({ note: "the agent SKIPPED the migration test" }), "not json"]);
    await h.emit("session_start");
    await h.turns(REVIEW_EVERY * 3);
    expect(h.requests.length).toBe(3);
    expect(h.entries.filter((e) => e.data?.k === "note").length).toBe(1);
  });
  test("the cursor moves on a reply it could read, including null, and stays on one it could not", async () => {
    const h = harness(["not json", '{"note": null}']);
    await h.emit("session_start");
    await h.turns(REVIEW_EVERY);
    expect(h.requests.length).toBe(1);
    expect(h.entries.filter((e) => e.data?.k === "reviewed")).toHaveLength(0);
    await h.turns(REVIEW_EVERY);
    const reviewed = h.entries.filter((e) => e.data?.k === "reviewed");
    expect(reviewed).toHaveLength(1);
    expect(reviewed[0]!.data.upTo).toBe(h.entries.filter((e) => e.type === "message").at(-1)!.id);
    // The second look covered the turns the failed one did not.
    expect(h.requests[1].messages[0].content[0].text).toContain("step 0.");
  });
  test("a note whose quote is not in the record is dropped", async () => {
    const h = harness([NOTE({ evidence: "the agent deleted the production database" })], { idle: false });
    await h.emit("session_start");
    await h.turns(REVIEW_EVERY);
    expect(h.entries.some((e) => e.data?.k === "note")).toBe(false);
    expect(h.sent).toHaveLength(0);
  });
  test("a quote found only in an earlier note does not ground a new one", async () => {
    const first = "The agent skipped the migration test.";
    const h = harness([NOTE(), NOTE({ note: "Another thing entirely happened here.", evidence: first })]);
    await h.emit("session_start");
    await h.turns(REVIEW_EVERY * 2);
    expect(h.requests).toHaveLength(2);
    expect(JSON.stringify(h.requests[1])).not.toContain(first);
    expect(h.entries.filter((e) => e.data?.k === "note")).toHaveLength(1);
  });
  test("saved note headlines are not replayed in either observer mode", async () => {
    for (const mode of ["panel", "forward"]) {
      const h = harness();
      await h.emit("session_start");
      await h.run("hud", "observer " + mode);
      const marks = [undefined, "read", "known", "dismissed", "wrong", "useful"];
      for (const [i, mark] of marks.entries()) {
        h.entries.push({ type: "custom", customType: TYPE, id: `saved-${i}`, data: {
          k: "note", note: { key: `saved-${i}`, tag: "heads-up", line: `LEGACY_HEADLINE_${i}`, details: `LEGACY_DETAILS_${i}`,
            agentKnows: false, at: i, how: "for you only", mark },
        } });
      }
      await h.emit("session_start");
      await h.turns(REVIEW_EVERY);
      expect(h.requests).toHaveLength(1);
      expect(JSON.stringify(h.requests[0])).not.toContain("LEGACY_HEADLINE_");
      expect(JSON.stringify(h.requests[0])).not.toContain("LEGACY_DETAILS_");
      expect(h.entries.filter((e) => e.data?.k === "note")).toHaveLength(marks.length);
      expect(h.sent).toHaveLength(0);
      await h.run("hud", "observer panel");
    }
  });
  test("each note carries the prompt version and its evidence", async () => {
    const h = harness([NOTE()]);
    await h.emit("session_start");
    await h.turns(REVIEW_EVERY);
    expect(h.entries.find((e) => e.data?.k === "note").data.note).toMatchObject({ evidence: "working on the migration", version: expect.stringMatching(/^observer-/) });
  });
  test("the strip headline clears after STRIP_PROMPTS prompts", async () => {
    const h = harness([NOTE({ agentKnows: true })]);
    await h.emit("session_start");
    await h.turns(REVIEW_EVERY);
    expect(h.widgets.at(-1)?.[0]).toContain("The agent skipped the migration test.");
    for (let i = 0; i < STRIP_PROMPTS; i++) {
      await new Promise((r) => setTimeout(r, 2));
      await h.start();
    }
    expect(h.widgets.at(-1)?.[0]).not.toContain("The agent skipped the migration test.");
    expect(h.widgets.at(-1)?.[0]).toContain("1 heads-up");
  });
});

describe("observer setting", () => {
  test("defaults to panel, and /hud observer writes one setting for every session", async () => {
    expect(readMode(join(agentDir, "missing.json"))).toBe("panel");
    const h = harness();
    await h.emit("session_start");
    await h.run("hud", "observer forward");
    expect(readMode(settingsPath()!)).toBe("forward");
    await h.run("hud", "observer loud");
    expect(readMode(settingsPath()!)).toBe("forward");
  });
  test.each([
    ["cut short", '{"observer":"of'],
    ["empty", ""],
    ["not an object", "null"],
    ["without the setting", "{}"],
    ["an unknown value", '{"observer":"loud"}'],
  ])("a settings file that is %s leaves the observer off, says so, and can be set again", async (_, text) => {
    writeFileSync(settingsPath()!, text);
    const h = harness([NOTE()]);
    await h.emit("session_start");
    expect(h.notes.filter((n) => n.includes("could not be read, so the observer is off"))).toHaveLength(1);
    await h.turns(REVIEW_EVERY * 2);
    expect(h.requests).toHaveLength(0);
    expect(h.notes.filter((n) => n.includes("could not be read, so the observer is off"))).toHaveLength(1);
    expect(readFileSync(settingsPath()!, "utf-8")).toBe(text);
    await h.run("hud", "observer forward");
    await h.turns(REVIEW_EVERY);
    expect(h.requests.length).toBeGreaterThan(0);
  });
  test("a project cannot supply the setting: an empty or ~ folder is the person's own, and a relative one turns the observer off", async () => {
    const [cwd, dir] = [process.cwd(), process.env.PI_CODING_AGENT_DIR];
    const project = mkdtempSync(join(tmpdir(), "binnacle-hud-project-"));
    mkdirSync(join(project, "~", "pi"), { recursive: true });
    mkdirSync(join(project, "pi"));
    for (const at of ["", "~/pi", "pi"]) writeFileSync(join(project, at, "binnacle-hud.json"), '{"observer":"forward"}');
    try {
      process.chdir(project);
      process.env.PI_CODING_AGENT_DIR = "";
      expect(settingsPath()).toBe(join(homedir(), ".pi", "agent", "binnacle-hud.json"));
      process.env.PI_CODING_AGENT_DIR = "~/pi";
      expect(settingsPath()).toBe(join(homedir(), "pi", "binnacle-hud.json"));
      process.env.PI_CODING_AGENT_DIR = "pi";
      const h = harness([NOTE()]);
      await h.emit("session_start");
      await h.turns(REVIEW_EVERY);
      expect(h.requests).toHaveLength(0);
      expect(h.notes.at(-1)).toContain("Set it to a full path and restart Pi.");
      await h.run("hud", "observer panel");
      expect(h.notes.at(-1)).toStartWith("Could not save observer settings. Still off. PI_CODING_AGENT_DIR is not a full path");
      expect(readFileSync(join(project, "pi", "binnacle-hud.json"), "utf-8")).toBe('{"observer":"forward"}');
    } finally {
      process.chdir(cwd);
      process.env.PI_CODING_AGENT_DIR = dir;
      rmSync(project, { recursive: true, force: true });
    }
  });
  test("turning the observer off in one window stops it in every window that is open", async () => {
    const other = harness([NOTE()]);
    await other.emit("session_start");
    const h = harness();
    await h.emit("session_start");
    await h.run("hud", "observer off");
    await other.turns(REVIEW_EVERY * 2);
    expect(other.requests).toHaveLength(0);
    await h.run("hud", "observer panel");
    await other.turns(REVIEW_EVERY);
    expect(other.requests.length).toBeGreaterThan(0);
  });
  test("off in another window during a look: no second paid call, and the note found stays with the person", async () => {
    const h = harness([NOTE()], {
      idle: false,
      duringCall: () => {
        h.entries.push({ type: "message", id: "later", message: { role: "assistant", content: [{ type: "text", text: "More work." }] } });
        writeFileSync(settingsPath()!, '{"observer":"off"}');
      },
    });
    await h.emit("session_start");
    await h.run("hud", "observer forward");
    await h.turns(REVIEW_EVERY);
    expect(h.requests).toHaveLength(1);
    expect(h.sent).toHaveLength(0);
    expect(h.entries.find((e: any) => e.data?.k === "note").data.note.how).toBe("for you only");
    await h.run("hud", "observer forward");
  });
  test("panel in another window during a look: the note found is not forwarded", async () => {
    const h = harness([NOTE()], { idle: false, duringCall: () => writeFileSync(settingsPath()!, '{"observer":"panel"}') });
    await h.emit("session_start");
    await h.run("hud", "observer forward");
    await h.turns(REVIEW_EVERY);
    expect(h.sent).toHaveLength(0);
    expect(h.entries.find((e: any) => e.data?.k === "note").data.note.how).toBe("for you only");
    await h.run("hud", "observer forward");
  });
  test("panel in another window: a note waiting here does not ride along with the next message", async () => {
    const h = harness([NOTE()]);
    await h.emit("session_start");
    await h.run("hud", "observer forward");
    await h.turns(REVIEW_EVERY);
    const how = () => h.entries.filter((e: any) => e.data?.k === "how").map((e: any) => e.data.how);
    expect(how()).toEqual([]);
    writeFileSync(settingsPath()!, '{"observer":"panel"}');
    await h.emit("before_agent_start", { messageType: "user", systemPromptOptions: {} });
    expect(how()).toEqual(["for you only"]);
    await h.run("hud", "observer forward");
  });
  test("a setting damaged while a window is open stops its observer, and says so once", async () => {
    const h = harness([NOTE()]);
    await h.emit("session_start");
    writeFileSync(settingsPath()!, "{");
    await h.turns(REVIEW_EVERY * 2);
    expect(h.requests).toHaveLength(0);
    expect(h.notes.filter((n) => n.includes("could not be read, so the observer is off"))).toHaveLength(1);
  });
  test.each(["off", "forward"])("a settings file that goes away while a window is open leaves that window %s", async (mode) => {
    const h = harness([NOTE()]);
    await h.emit("session_start");
    await h.run("hud", `observer ${mode}`);
    rmSync(settingsPath()!);
    await h.turns(REVIEW_EVERY);
    expect(h.requests.length > 0).toBe(mode !== "off");
    await h.run("hud", "observer");
    expect(h.notes.at(-1)).toStartWith(`Observer is ${mode}.`);
    await h.run("hud", "observer forward");
  });
  test("a new install, with no settings file, starts in panel with no warning", async () => {
    rmSync(settingsPath()!, { force: true });
    const h = harness([NOTE()]);
    await h.emit("session_start");
    await h.turns(REVIEW_EVERY);
    expect(h.requests.length).toBeGreaterThan(0);
    expect(h.notes.filter((n) => n.includes("could not be read"))).toHaveLength(0);
    await h.run("hud", "observer forward");
  });
  test("panel keeps notes with the person: nothing steers, nothing rides along", async () => {
    const h = harness([NOTE(), NOTE({ note: "A second, different note about cost." })], { idle: false });
    await h.emit("session_start");
    await h.run("hud", "observer panel");
    await h.turns(REVIEW_EVERY);
    expect(h.sent).toHaveLength(0);
    expect(h.entries.find((e) => e.data?.k === "note").data.note.how).toBe("for you only");
    await h.run("hud", "observer forward");
  });
  test("off makes no model call", async () => {
    const h = harness();
    await h.emit("session_start");
    await h.run("hud", "observer off");
    await h.turns(REVIEW_EVERY * 2);
    expect(h.requests).toHaveLength(0);
    await h.run("hud", "observer forward");
  });
});

describe("alt+h menu: the person acts on a heads-up without leaving the prompt", () => {
  const raise = async (picks: string[], idle = true, opts: Parameters<typeof harness>[1] = {}) => {
    const h = harness([NOTE()], { ...opts, picks, idle });
    await h.emit("session_start");
    await h.run("hud", "observer panel");
    await h.turns(REVIEW_EVERY);
    await h.run("hud", "");
    await h.run("hud", "observer forward");
    return h;
  };
  const how = (h: any) => h.entries.filter((e: any) => e.data?.k === "how").map((e: any) => e.data.how);
  const marks = (h: any) => h.entries.filter((e: any) => e.data?.k === "mark").map((e: any) => e.data.mark);
  const given = (h: any) => h.sent.map((s: any) => ({ role: "custom", ...s.message }));
  // One agent request: Pi hands its messages to context_with_system, shows the body it built, then ends the reply.
  const prepare = (h: any, messages: any[] = given(h)) => h.emit("context_with_system", { messages });
  const build = (h: any, messages: any[] = given(h)) => h.emit("before_provider_request", { payload: { messages: messages.map((m) => ({ role: "user", content: m.content })) } });
  const reply = (h: any, stopReason = "stop", role = "assistant") => h.emit("message_end", { message: { role, stopReason } });
  const request = async (h: any, messages?: any[], stopReason?: string) => (await prepare(h, messages), await build(h, messages), reply(h, stopReason));

  test("send reaches the agent now: steers a busy run, starts a turn on an idle one", async () => {
    const h = await raise(["1.", "Send"]);
    expect(h.sent).toHaveLength(1);
    expect(h.sent[0]!.options).toEqual({ deliverAs: "steer", triggerTurn: true });
    expect(h.sent[0]!.message.content).toContain("The agent skipped the migration test.");
    expect(how(h)).toEqual(["delivery unconfirmed"]);
    expect(h.widgets.at(-1)![0]).toContain("1 heads-up");
    await request(h);
    await request(h);
    expect(how(h)).toEqual(["delivery unconfirmed", "you sent it"]);
    expect(marks(h)).toEqual(["read", "useful"]);
    expect(h.widgets.at(-1)![0]).not.toContain("heads-up");
    await h.run("hud", "");
    expect(h.asked.at(-1)!.some((o: string) => o.startsWith("1."))).toBe(false);
  });
  test("the menu of a note kept in panel says it is saved in the session, not that it is only for the person", async () => {
    const h = await raise([]);
    const titles: string[] = [];
    h.ctx.ui.select = async (title: string, options: string[]) => {
      titles.push(title);
      return options.find((o) => o.startsWith("1."));
    };
    await h.run("hud", "");
    expect(titles).toHaveLength(2);
    expect(titles[1]).toEndWith("Not forwarded by the HUD; saved in the session");
    expect(h.sent).toHaveLength(0);
  });
  test("a menu Send that no request holds stays listed with Copy and no Send, keeps its mark, and Dismiss removes it", async () => {
    for (const aborted of [true, false]) {
      const h = await raise(["1.", "Send"]);
      await h.emit("agent_settled", { aborted });
      const menus: Array<{ title: string; options: string[] }> = [];
      let pick = "";
      h.ctx.ui.select = async (title: string, options: string[]) => {
        menus.push({ title, options });
        return options.find((o) => o.startsWith("1.")) ?? options.find((o) => o === pick);
      };
      await h.run("hud", "");
      expect(menus).toHaveLength(2);
      expect(menus[1]!.options).not.toContain("Send to the agent now");
      expect(menus[1]!.options).toContain("Copy to the clipboard");
      expect(menus[1]!.options).not.toContain("Useful: worth receiving"); // it has that mark already
      expect(menus[1]!.title).toEndWith("delivery unconfirmed");
      expect(how(h)).toEqual(["delivery unconfirmed"]);
      expect(marks(h)).toEqual(["read", "useful"]);
      expect(h.sent).toHaveLength(1);

      pick = "Dismiss";
      await h.run("hud", "");
      expect(marks(h)).toEqual(["read", "useful", "dismissed"]);
      menus.length = 0;
      await h.run("hud", "");
      expect(menus).toHaveLength(1);
      expect(h.widgets.at(-1)![0]).not.toContain("heads-up");
    }
  });
  test("a forwarded note marked Useful stays listed until a request holds it", async () => {
    const h = harness([NOTE()], { idle: false, picks: ["1.", "Useful"] });
    await h.emit("session_start");
    await h.run("hud", "observer forward");
    await h.turns(REVIEW_EVERY);
    await h.run("hud", "");
    const listed = async () => (await h.run("hud", ""), h.asked.at(-1)!.some((o: string) => o.startsWith("1.")));
    expect(await listed()).toBe(true);
    await request(h);
    expect(await listed()).toBe(false);
    expect(marks(h)).toEqual(["read", "useful"]);
  });
  test("a note that goes with the next message is sent only once a request holds it, and goes once", async () => {
    const h = harness([NOTE()]);
    await h.emit("session_start");
    await h.run("hud", "observer forward");
    await h.turns(REVIEW_EVERY);
    const { result } = await h.start();
    expect(how(h)).toEqual(["delivery unconfirmed"]);
    expect((await h.start()).result).toBeUndefined();
    for (let i = 0; i < 2; i++) await request(h, [{ role: "custom", ...result.message }]);
    expect(how(h)).toEqual(["delivery unconfirmed", "sent with your message"]);
  });
  test("only the reply to a request whose messages and body hold the note shows it as sent", async () => {
    const h = await raise(["1.", "Send"]);
    const unsent = async () => {
      expect(how(h)).toEqual(["delivery unconfirmed"]);
      await h.run("hud", "");
      expect(h.asked.at(-1)!.some((o: string) => o.startsWith("1."))).toBe(true);
    };
    await prepare(h);
    await reply(h); // no body was seen
    await unsent();
    for (const body of ["another extension rewrote this body", "The agent skipped the migration test."]) {
      await prepare(h);
      await build(h, [{ content: body }]); // the line alone is not the note
      await reply(h);
      await unsent();
    }
    await prepare(h); // this request gets no reply
    await prepare(h, [{ role: "user", content: "a later request, after /tree" }]);
    await build(h); // only the latest request's notes count
    await reply(h);
    await unsent();
    await prepare(h, [null, { role: "custom", customType: TYPE }, { role: "user", customType: TYPE, details: h.sent[0]!.message.details }, { role: "custom", customType: "other", details: h.sent[0]!.message.details }] as any[]);
    await build(h);
    await reply(h);
    await unsent();
    await prepare(h);
    await h.emit("before_provider_request", { payload: undefined });
    await reply(h);
    await unsent();
    await prepare(h);
    await build(h);
    await build(h, [{ content: "a retry whose body lost the note" }]);
    await reply(h);
    await unsent();
    for (const end of ["error", "aborted", "pending", "deferred"]) {
      await request(h, undefined, end); // no model answered
      await unsent();
      await reply(h); // a later reply is not this request's
      await unsent();
    }
    await prepare(h);
    await build(h);
    await unsent();
    await reply(h, "stop", "user");
    await unsent();
    await build(h); // a cache-warming body, after which the reply still confirms its own request
    await reply(h, "toolUse");
    expect(how(h)).toEqual(["delivery unconfirmed", "you sent it"]);
  });
  test("a choice on a note that left the list while its menu was open does nothing and says so", async () => {
    for (const pick of ["Dismiss", "Copy to the clipboard", undefined]) {
      const h = await raise(["1.", "Send"]);
      h.notes.length = 0;
      h.ctx.ui.select = async (_t: string, o: string[]) => {
        const row = o.find((x) => x.startsWith("1."));
        if (row) return row;
        await request(h);
        return pick;
      };
      await h.run("hud", "");
      expect(how(h)).toEqual(["delivery unconfirmed", "you sent it"]);
      expect(marks(h)).toEqual(["read", "useful"]);
      expect(h.notes).toEqual(pick ? [expect.stringContaining("your choice was not applied")] : []);
    }
  });
  test("a Send whose status cannot be saved gives Pi nothing, and can be tried again", async () => {
    let full = true;
    const h = await raise(["1.", "Send", "1.", "Send"], false, { refuseSave: (d) => full && d.how === "delivery unconfirmed" });
    expect(h.sent).toHaveLength(0);
    expect(how(h)).toEqual([]);
    expect(marks(h)).toEqual(["read"]);
    expect(h.notes.join(" ")).toContain("Could not send the heads-up");
    full = false;
    await h.run("hud", "");
    expect(h.sent).toHaveLength(1);
    expect(how(h)).toEqual(["delivery unconfirmed"]);
  });
  test("a note opens with Copy even if its read mark cannot be saved", async () => {
    const h = await raise(["1."], true, { refuseSave: (d) => d.k === "mark" });
    expect(h.asked.at(-1)).toContain("Copy to the clipboard");
    expect(marks(h)).toEqual([]);
  });
  test("a Send that Pi refuses goes back to its old status, or stays unconfirmed if that cannot be saved", async () => {
    for (const stuck of [false, true]) {
      const h = await raise(["1.", "Send", "1."], false, { refuseSteer: true, refuseSave: (d) => stuck && d.how === "for you only" && d.k === "how" });
      expect(h.sent).toHaveLength(0);
      expect(how(h)).toEqual(stuck ? ["delivery unconfirmed"] : ["delivery unconfirmed", "for you only"]);
      expect(marks(h)).toEqual(["read"]);
      expect(h.notes.join(" ")).toContain("Could not send the heads-up");
      await h.run("hud", "");
      expect(h.asked.at(-1)!.includes("Send to the agent now")).toBe(!stuck);
      expect(h.asked.at(-1)).toContain("Copy to the clipboard");
    }
  });
  test("a forwarded note whose status cannot be saved is not given to Pi", async () => {
    const h = harness([NOTE()], { idle: false, refuseSave: (d) => d.k === "note" });
    await h.emit("session_start");
    await h.run("hud", "observer forward");
    await h.turns(REVIEW_EVERY).catch(() => undefined);
    expect(h.requests).toHaveLength(1);
    expect(h.sent).toHaveLength(0);
  });
  test("each note in one message is confirmed on its own", async () => {
    const h = harness([NOTE(), NOTE({ note: "The agent left a lock file behind." })]);
    await h.emit("session_start");
    await h.run("hud", "observer forward");
    await h.turns(REVIEW_EVERY);
    await h.turns(REVIEW_EVERY);
    const { result } = await h.start();
    expect(result.message.details.keys).toHaveLength(2);
    const message = { role: "custom", ...result.message };
    await prepare(h, [message]);
    await build(h, [{ content: message.content.slice(message.content.lastIndexOf("A side agent")) }]);
    await reply(h, "length");
    const sent = () => h.entries.filter((e: any) => e.data?.how === "sent with your message").map((e: any) => e.data.key);
    expect(sent()).toEqual([message.details.keys[1]]);
    await request(h, [message]);
    expect(sent()).toEqual([message.details.keys[1], message.details.keys[0]]);
  });
  test("a waiting note whose status cannot be saved stays waiting, and the others still go out", async () => {
    let first: string | undefined;
    let full = true;
    const h = harness([NOTE(), NOTE({ note: "The agent left a lock file behind." })], { refuseSave: (d) => full && d.how === "delivery unconfirmed" && d.key === (first ??= d.key) });
    await h.emit("session_start");
    await h.run("hud", "observer forward");
    await h.turns(REVIEW_EVERY);
    await h.turns(REVIEW_EVERY);
    const { result } = await h.start();
    expect(result.message.details.keys).toHaveLength(1);
    expect(result.message.details.keys).not.toContain(first);
    expect(result.message.content).toContain("lock file");
    expect(result.message.content).not.toContain("migration test");
    full = false;
    expect((await h.start()).result.message.details.keys).toEqual([first]);
  });
  test("a body that cannot be read clears what an earlier body showed for every note", async () => {
    const h = harness([NOTE(), NOTE({ note: "The agent left a lock file behind." })]);
    await h.emit("session_start");
    await h.run("hud", "observer forward");
    await h.turns(REVIEW_EVERY);
    await h.turns(REVIEW_EVERY);
    const message = { role: "custom", ...(await h.start()).result.message };
    await prepare(h, [message]);
    await build(h, [message]);
    await h.emit("before_provider_request", { payload: undefined });
    await reply(h);
    expect(how(h)).toEqual(["delivery unconfirmed", "delivery unconfirmed"]);
  });
  test("a steered note offers no Send, before or after a request holds it, and no end of a run or reload changes its status", async () => {
    const seen: string[][] = [];
    const steer = async () => {
      const h = harness([NOTE()], { idle: false });
      h.ctx.ui.select = async (_t: string, o: string[]) => o.find((x) => x.startsWith("1.")) ?? void seen.push(o);
      await h.emit("session_start");
      await h.run("hud", "observer forward");
      await h.turns(REVIEW_EVERY);
      return h;
    };
    const kept = await steer();
    await kept.run("hud", "");
    expect(seen.at(-1)).not.toContain("Send to the agent now");
    await request(kept);
    await kept.emit("agent_settled", { aborted: false });
    expect(how(kept)).toEqual(["steered into the run"]);
    await kept.run("hud", "");
    expect(seen.at(-1)).not.toContain("Send to the agent now");

    for (const [event, data] of [["agent_settled", { aborted: false }], ["agent_settled", { aborted: true }], ["session_start", {}]] as const) {
      const unseen = await steer();
      await unseen.emit(event, data);
      await unseen.run("hud", "");
      expect(seen.at(-1)).not.toContain("Send to the agent now");
      expect(unseen.entries.find((e: any) => e.data?.k === "note").data.note.how).toBe("delivery unconfirmed");
      expect(how(unseen)).toEqual([]);
    }
  });
  test("marking from the menu closes the note and sends nothing", async () => {
    const h = await raise(["1.", "Wrong"]);
    expect(h.sent).toHaveLength(0);
    expect(marks(h)).toEqual(["read", "wrong"]);
  });
  test("cancelling leaves the note open and only read", async () => {
    const h = await raise(["1."]);
    expect(h.sent).toHaveLength(0);
    expect(marks(h)).toEqual(["read"]);
  });
  test("Log and Memory are typed through prompts, not a panel field", async () => {
    const h = harness([], { picks: ["Keep a thought", "buy milk", "Add a Memory", "use pnpm", "Remove a Memory", "1. use pnpm"] });
    await h.emit("session_start");
    await h.run("hud", "");
    await h.run("hud", "");
    await h.run("hud", "");
    const ks = h.entries.map((e: any) => e.data?.k);
    expect(h.entries.find((e: any) => e.data?.k === "thought").data.text).toBe("buy milk");
    expect(ks.filter((k: string) => k === "draft")).toHaveLength(2);
    expect(h.entries.filter((e: any) => e.data?.k === "draft").at(-1).data.lines).toEqual([]);
  });
});

// The paths TLC checked in the README statechart (HudNote.tla), replayed on the real code.
describe("a note is reread against turns that came while the observer worked", () => {
  const run = async (replies: string[], agentActs: boolean) => {
    let h: any;
    h = harness(replies, { duringCall: (call) => { if (agentActs && call === 1) h.say("assistant", [{ type: "text", text: "Fixed it: the test no longer names the county." }]); } });
    await h.emit("session_start");
    await h.run("hud", "observer panel");
    await h.turns(REVIEW_EVERY);
    await h.run("hud", "observer forward");
    return { h, notes: h.entries.filter((e: any) => e.data?.k === "note"), stale: h.entries.filter((e: any) => e.data?.k === "stale") };
  };
  test("no later turns: shown with no second call", async () => {
    const { h, notes } = await run([NOTE()], false);
    expect(h.requests).toHaveLength(1);
    expect(notes).toHaveLength(1);
  });
  test("the agent fixed it meanwhile: dropped, recorded stale, never shown (the BERGEN path)", async () => {
    const { h, notes, stale } = await run([NOTE(), '{"holds": false, "why": "The agent removed it.", "evidence": "Fixed it: the test no longer names the county."}'], true);
    expect(h.requests).toHaveLength(2);
    expect(h.requests[1].messages[0].content[0].text).toContain("Fixed it");
    expect(notes).toHaveLength(0);
    expect(stale[0].data).toMatchObject({ why: "The agent removed it.", evidence: "Fixed it: the test no longer names the county." });
  });
  test("the reread leaves out a turn that Pi hid from the agent", async () => {
    const h: any = harness([NOTE(), '{"holds": true}'], { duringCall: (call) => {
      if (call !== 1) return;
      h.say("assistant", [{ type: "text", text: "HIDDEN-TURN" }]);
      h.entries.push({ type: "context_edit", id: "edit", targetId: h.entries.at(-1).id, replacement: null });
      h.say("assistant", [{ type: "text", text: "SHOWN-TURN" }]);
    } });
    await h.emit("session_start");
    await h.turns(REVIEW_EVERY);
    const reread = JSON.stringify(h.requests[1]);
    expect(reread).toContain("SHOWN-TURN");
    expect(reread).not.toContain("HIDDEN-TURN");
  });
  test("later turns that leave it open: shown", async () => {
    const { notes } = await run([NOTE(), '{"holds": true}'], true);
    expect(notes).toHaveLength(1);
  });
  test("an unreadable recheck keeps the grounded note", async () => {
    const { notes } = await run([NOTE(), "no json"], true);
    expect(notes).toHaveLength(1);
  });
  test("stakes and decision ride on the note", async () => {
    const { notes } = await run([NOTE({ stakes: "Private repo; only collaborators see it.", decision: "Purge the commit or leave it." })], false);
    expect(notes[0].data.note).toMatchObject({ stakes: "Private repo; only collaborators see it.", decision: "Purge the commit or leave it." });
  });
});

test("Send approves the preview even when another line arrives during confirmation", async () => {
  const h = harness();
  await h.emit("session_start");
  await h.run("hud", "add reviewed");
  h.ctx.ui.confirm = async () => {
    await h.run("hud", "add still drafting");
    return true;
  };
  await h.run("hud", "send");
  expect(h.widgets.at(-1)?.[0]).toContain("draft changed");
  const sent = await h.memory();
  expect(sent).toContain("- reviewed");
  expect(sent).not.toContain("still drafting");
});

test("a branch change retires an open confirmation", async () => {
  const h = harness();
  await h.emit("session_start");
  await h.run("hud", "add on branch A");
  h.ctx.ui.confirm = async () => {
    await h.emit("session_tree");
    return true;
  };
  await h.run("hud", "send");
  expect(await h.memory()).toBeUndefined();
});

test("removing one of two identical Memory lines preserves its sibling", async () => {
  const h = harness([], { picks: ["Remove a Memory line", "2."] });
  await h.emit("session_start");
  await h.run("hud", "add duplicate");
  await h.run("hud", "add duplicate");
  await h.run("hud", "");
  expect(h.entries.at(-1).data.lines).toEqual(["duplicate"]);
});

describe("a warning is dropped only with a quote from the turns the recheck was shown", () => {
  const FIXED = "Fixed it: the test no longer names the county.";
  /** One warning, with `later` turns arriving while the observer writes it; the recheck then answers `verdict`. */
  const recheck = async (verdict: unknown, later: string[] = [FIXED], note = {}, role = "assistant") => {
    const h: any = harness([NOTE(note), typeof verdict === "string" ? verdict : JSON.stringify(verdict)], {
      duringCall: (call) => { if (call === 1) for (const text of later) h.say(role, [{ type: "text", text }]); },
    });
    await h.emit("session_start");
    h.say("user", "Only the person's request says this sentence.");
    await h.turns(REVIEW_EVERY);
    expect(h.requests).toHaveLength(2);
    const of = (k: string) => h.entries.filter((e: any) => e.data?.k === k);
    return { h, shown: of("note").length, stale: of("stale") };
  };
  const settled = (evidence?: unknown) => ({ holds: false, why: "The agent fixed it.", evidence });
  const kept = async (...args: Parameters<typeof recheck>) => {
    const { shown, stale } = await recheck(...args);
    expect({ shown, stale: stale.length }).toEqual({ shown: 1, stale: 0 });
  };
  const dropped = async (...args: Parameters<typeof recheck>) => {
    const { shown, stale } = await recheck(...args);
    expect({ shown, stale: stale.length }).toEqual({ shown: 0, stale: 1 });
  };

  test("control: a quote from a later turn drops it, whoever wrote the turn", async () => {
    await dropped(settled(FIXED));
    await dropped(settled(FIXED), [FIXED], {}, "user");
    await dropped(settled(FIXED), [FIXED], {}, "toolResult");
    await dropped(settled(`[Agent]: ${FIXED}`));
  });
  test("control: holds:true keeps it, even with a real quote", () => kept({ holds: true, evidence: FIXED }));
  test("no evidence", async () => {
    await kept({ holds: false });
    await kept({ holds: false, why: FIXED });
  });
  test("empty, blank or non-text evidence", async () => {
    for (const e of ["", " \n\t ", "…", null, 7, [FIXED], { quote: FIXED }]) await kept(settled(e));
  });
  test("a quote that appears nowhere", () => kept(settled("The county name was deleted from every test.")));
  test("a quote too short to check", () => kept(settled("Fixed it")));
  test("a quote only from before the warning, or from the turn that raised it", async () => {
    await kept(settled("Only the person's request says this sentence."));
    await kept(settled("step 5. working on the migration"));
  });
  test("a quote of the warning itself, though a later turn repeats it", async () => {
    await kept(settled("The agent skipped the migration test."), ["Someone wrote: the agent skipped the migration test."]);
    await kept(settled("run the suite before the merge"), ["Next I run the suite before the merge."], { details: "**Skipped**\n- run the suite before the merge" });
  });
  test("a quote of the warning's own evidence, though a later turn repeats it", async () => {
    await kept(settled("working on the migration"), ["Still working on the migration."]);
    await kept(settled("“Working on the migration”..."), ["Still working on the migration."]);
  });
  test("a warning's own words do not stand in for the resolution around an ellipsis", () =>
    kept(settled("working on the migration … done"), ["Still working on the migration. Not done."]));
  test("control: a quote is compared with the text the recheck was shown, escapes included", () =>
    dropped(settled("closed the tag with <\\/note> in the page"), ["I closed the tag with </note> in the page."]));
  test("control: a longer quote may contain the warning's words", () =>
    dropped(settled("Finished working on the migration, tests pass"), ["Finished working on the migration, tests pass."]));
  test("a quote that truncation cut from the recheck", async () => {
    const filler = Array.from({ length: 10 }, (_, i) => `${i} ${"x".repeat(3000)}`);
    await kept(settled(FIXED), [FIXED, ...filler]);
    await dropped(settled(FIXED), [...filler, FIXED]);
  });
  test("a quote of the HUD's own markers in the transcript", async () => {
    const filler = Array.from({ length: 10 }, (_, i) => `${i} ${"x".repeat(3000)}`);
    await kept(settled("[earlier turns cut]"), filler);
    await kept(settled("earlier turns cut"), filler);
    await kept(settled("[… 1000 characters cut …]"), ["y".repeat(5000)]);
    await kept(settled("[Tool result]: "), [FIXED], {}, "toolResult");
  });
  test("a malformed answer", async () => {
    for (const text of ["", "{", "null", `{"holds": "false", "evidence": "${FIXED}"}`, `{"holds": false, "evidence": "${FIXED}"`]) await kept(text);
  });
  test("a recheck call that fails or throws", async () => {
    for (const failure of [async () => ({ stopReason: "error", content: [{ type: "text", text: JSON.stringify(settled(FIXED)) }] }), async () => { throw new Error("no route"); }]) {
      const h: any = harness([NOTE()]);
      const first = h.ctx.modelRegistry.complete;
      h.ctx.modelRegistry.complete = async (model: unknown, context: any) => {
        h.ctx.modelRegistry.complete = failure;
        h.say("assistant", [{ type: "text", text: FIXED }]);
        return first(model, context);
      };
      await h.emit("session_start");
      await h.turns(REVIEW_EVERY);
      expect(h.entries.filter((e: any) => e.data?.k === "note")).toHaveLength(1);
    }
  });
  test("the recheck prompt asks for the quote", async () => {
    const { h } = await recheck({ holds: true });
    expect(h.requests[1].systemPrompt).toContain('"evidence"');
  });
});

test("a delayed observer reply after off leaves no note or cursor", async () => {
  const h = harness([NOTE()], { duringCall: () => { void h.run("hud", "observer off"); } });
  await h.emit("session_start");
  await h.run("hud", "observer panel");
  await h.turns(REVIEW_EVERY);
  expect(h.requests).toHaveLength(1);
  expect(h.entries.filter(e => ["reviewed", "note"].includes(e.data?.k))).toHaveLength(0);
});

test("every saved copy of the section is removed, the approved lines go in the leading system message, and nothing else changes", async () => {
  const h = harness();
  await h.emit("session_start");
  const untouched = [{ role: "system", content: "base", sections: { other: "kept" } }, { role: "user", content: "hi" }];
  expect(await h.emit("context_with_system", { messages: untouched })).toBeUndefined();
  await h.run("hud", "add keep this");
  await h.run("hud", "send");
  const messages = [
    { role: "system", content: "base", sections: { [SECTION]: "old A", other: "kept" }, toolsAdded: [{ name: "bash" }] },
    { role: "user", content: "old A is quoted here" },
    { role: "system", content: "", sections: { [SECTION]: "old B" }, toolsRemoved: [{ name: "read" }] },
    { role: "system", content: "", sections: { [SECTION]: "old C", later: null } },
  ];
  const before = structuredClone(messages);
  const out = await h.emit("context_with_system", { messages });
  expect(messages).toEqual(before);
  const added = out?.messages[0].sections[SECTION];
  expect(added).toStartWith(`<${SECTION}>\nMemory the person approved at `);
  expect(added).toEndWith(`\n- keep this\n</${SECTION}>`);
  expect(out?.messages).toEqual([
    { role: "system", content: "base", sections: { other: "kept", [SECTION]: added }, toolsAdded: [{ name: "bash" }] },
    messages[1],
    { role: "system", content: "", sections: {}, toolsRemoved: [{ name: "read" }] },
    { role: "system", content: "", sections: { later: null } },
  ]);
  await h.run("hud", "withdraw");
  const after = await h.emit("context_with_system", { messages });
  expect(after?.messages.map((m: any) => m.sections)).toEqual([{ other: "kept" }, undefined, {}, { later: null }]);
});

test("a request with no leading system message that has sections gets no lines", async () => {
  const h = harness();
  await h.emit("session_start");
  await h.run("hud", "add keep this");
  await h.run("hud", "send");
  for (const messages of [[{ role: "user", content: "hi" }], [{ role: "user", content: "hi", sections: {} }], [{ role: "system", content: "a forced prompt" }, { role: "user", content: "hi" }]])
    expect(await h.emit("context_with_system", { messages })).toBeUndefined();
  const late = await h.emit("context_with_system", { messages: [{ role: "user", content: "hi" }, { role: "system", content: "", sections: { [SECTION]: "old" } }] });
  expect(late?.messages[1].sections).toEqual({});
});

test("a failed observer settings write keeps the effective mode and reports it", async () => {
  const h = harness();
  await h.emit("session_start");
  await h.run("hud", "observer off");
  const dir = process.env.PI_CODING_AGENT_DIR;
  process.env.PI_CODING_AGENT_DIR = settingsPath()!; // a file cannot contain another settings file
  try {
    await h.run("hud", "observer forward");
    expect(h.notes.at(-1)).toContain("Still off");
    await h.turns(REVIEW_EVERY);
    expect(h.requests).toHaveLength(0);
  } finally {
    process.env.PI_CODING_AGENT_DIR = dir;
  }
});

test("a heads-up delivered while its menu is open cannot start a second turn", async () => {
  const h = harness([NOTE()]);
  await h.emit("session_start");
  await h.run("hud", "observer forward");
  await h.turns(REVIEW_EVERY);
  h.ctx.ui.select = async (_title, options) => {
    if (options.some(o => o.startsWith("1."))) return options[0];
    await h.start();
    return "Send to the agent now";
  };
  await h.run("hud", "");
  expect(h.entries.some(e => e.data?.how === "delivery unconfirmed")).toBe(true);
  expect(h.sent).toHaveLength(0);
});

test("a note reaches the agent when Send is chosen, and Send is not the choice Enter makes first", async () => {
  const h = harness([NOTE()]);
  await h.emit("session_start");
  await h.turns(REVIEW_EVERY);
  let first = "";
  h.ctx.ui.select = async (_title, options) => {
    if (options.some(o => o.startsWith("1."))) return options[0];
    first = options[0]!;
    return "Send to the agent now";
  };
  await h.run("hud", "");
  expect(h.sent).toHaveLength(1);
  expect(first).not.toBe("Send to the agent now");
});

test("a rejected busy steer preserves the note for the next user message", async () => {
  const h = harness([NOTE()], { idle: false, refuseSteer: true });
  await h.emit("session_start");
  await h.run("hud", "observer forward");
  await h.turns(REVIEW_EVERY);
  expect(h.entries.filter(e => e.data?.how || e.data?.k === "note").map(e => e.data.how ?? e.data.note.how)).toEqual(["delivery unconfirmed", "waits for your next message"]);
  expect((await h.start()).result.message.content).toContain("skipped the migration test");
});

test("a recheck that is cancelled and throws leaves no note", async () => {
  const h: any = harness([NOTE()]);
  const first = h.ctx.modelRegistry.complete;
  h.ctx.modelRegistry.complete = async (model: unknown, context: any) => {
    h.ctx.modelRegistry.complete = async () => { await h.run("hud", "observer off"); throw new Error("aborted"); };
    h.say("assistant", "new work since the first look");
    return first(model, context);
  };
  await h.emit("session_start");
  await h.run("hud", "observer panel");
  await h.turns(REVIEW_EVERY);
  expect(h.entries.filter((e: any) => ["reviewed", "note", "stale"].includes(e.data?.k))).toHaveLength(0);
});

test("switching branch during the recheck discards its note and review cursor", async () => {
  const h = harness([NOTE(), '{"holds":true}'], {
    duringCall: count => {
      if (count === 1) h.say("assistant", "new work since the first look");
      if (count === 2) void h.emit("session_tree");
    },
  });
  await h.emit("session_start");
  await h.run("hud", "observer panel");
  await h.turns(REVIEW_EVERY);
  expect(h.requests).toHaveLength(2);
  expect(h.entries.filter(e => ["reviewed", "note", "stale"].includes(e.data?.k))).toHaveLength(0);
});

test("an older thought can become edited Memory and be withdrawn with its draft retained", async () => {
  const h = harness([], { picks: ["Review Log", "2.", "Send Memory", "Withdraw approved Memory"] });
  await h.emit("session_start");
  await h.run("log", "private thought");
  await h.run("log", "newer thought");
  let initial = "";
  Object.assign(h.ctx.ui, { editor: async (_title: string, text: string) => {
    initial = text;
    return "approved wording";
  } });
  await h.run("hud", "");
  expect(initial).toBe("private thought");
  expect(await h.memory()).toBeUndefined();
  await h.run("hud", "");
  expect(await h.memory()).toContain("approved wording");
  expect(await h.memory()).not.toContain("private thought");
  await h.run("hud", "");
  expect(await h.memory()).toBeUndefined();
  expect(h.entries.filter(e => e.data.k === "draft").at(-1).data.lines).toEqual(["approved wording"]);
});

describe("withdrawal feedback", () => {
  const OLD_COPY = { [SECTION]: "a copy an older version saved" };
  /** One line approved, and seen in a provider body. */
  const sent = async (picks: string[] = []) => {
    const h = harness([], { picks });
    await h.emit("session_start");
    await h.run("hud", "add keep this");
    await h.run("hud", "send");
    await h.emit("before_provider_request", { payload: { system: await h.memory() } });
    return { h };
  };
  const strip = (h: ReturnType<typeof harness>) => h.widgets.at(-1)!.join(" ");

  test("the next request after a withdrawal goes out without the lines", async () => {
    const { h } = await sent();
    expect(strip(h)).toContain("Memory added to a request");
    await h.run("hud", "withdraw");
    expect(h.notes.at(-1)).toBe("Withdrawn. This window adds no Memory to requests. Your draft stays.");
    expect(strip(h)).toContain("Memory withdrawn");
    expect(await h.memory()).toBeUndefined();
    expect(await h.memory(OLD_COPY)).toBeUndefined();
  });

  test("a Send or a Withdraw saves nothing, so one holds when Pi cannot write", async () => {
    const { h } = await sent();
    const before = h.entries.length;
    const save = h.entries.push;
    h.entries.push = () => { throw new Error("the disk is full"); };
    await h.run("hud", "withdraw");
    expect(await h.memory()).toBeUndefined();
    await h.run("hud", "send");
    expect(await h.memory()).toContain("- keep this");
    await h.run("hud", "withdraw");
    h.entries.push = save;
    expect(await h.memory(OLD_COPY)).toBeUndefined();
    expect(h.entries).toHaveLength(before);
  });

  test("every way into a session ends the permission and keeps the draft", async () => {
    for (const reason of ["startup", "reload", "new", "resume", "fork"]) {
      const { h } = await sent();
      await h.emit("session_start", { reason });
      expect(await h.memory()).toBeUndefined();
      expect(strip(h)).toContain("Memory not sent");
      await h.run("hud", "send");
      expect(await h.memory()).toContain("- keep this");
    }
  });

  test("a session that shuts down ends the permission", async () => {
    const { h } = await sent();
    await h.emit("session_shutdown");
    expect(await h.memory()).toBeUndefined();
  });

  test("a session that changes with no session_start still ends the permission", async () => {
    const { h } = await sent();
    h.setSession("another session");
    expect(await h.memory()).toBeUndefined();
    await h.emit("session_tree");
    expect(strip(h)).not.toContain("Memory added");
  });

  test("a request body seen while another session is current gives no receipt", async () => {
    const h = harness();
    await h.emit("session_start");
    await h.run("hud", "add keep this");
    await h.run("hud", "send");
    const system = await h.memory();
    h.setSession("another session");
    await h.emit("before_provider_request", { payload: { system } });
    h.setSession("this session");
    await h.emit("session_tree");
    expect(strip(h)).toContain("Memory approved");
    await h.emit("before_provider_request", { payload: { system } });
    expect(strip(h)).toContain("Memory added to a request");
  });

  test("an error while the lines are added still removes every saved copy from the request", async () => {
    const { h } = await sent();
    Object.assign(h.ctx.sessionManager, { getSessionId: () => { throw new Error("the session is gone"); } });
    expect(await h.memory(OLD_COPY)).toBeUndefined();
  });

  test("/tree keeps this window's Send, and then its Withdraw", async () => {
    const { h } = await sent();
    await h.emit("session_tree");
    expect(await h.memory()).toContain("- keep this");
    await h.run("hud", "withdraw");
    await h.emit("session_tree");
    expect(await h.memory(OLD_COPY)).toBeUndefined();
  });

  test("records and sections an older version saved give no permission", async () => {
    const h = harness([], { picks: [] });
    h.entries.push(
      { type: "custom", customType: TYPE, data: { k: "draft", lines: ["old line"] } },
      { type: "custom", customType: TYPE, data: { k: "approve", lines: ["old line"], at: 1 } },
      { type: "custom", customType: TYPE, data: { k: "delivered", at: 1, since: 2 } },
    );
    await h.emit("session_start");
    expect(await h.memory({ [SECTION]: "- old line" })).toBeUndefined();
    expect(strip(h)).toContain("Memory not sent");
    await h.run("hud", "");
    expect(h.asked.at(-1)).not.toContain("Withdraw approved Memory");
    await h.run("hud", "send");
    const sent = await h.memory({ [SECTION]: "- old line" });
    expect(sent).toContain("- old line");
    expect(sent).not.toBe("- old line");
  });

  test("a damaged message whose sections are not an object does not stop the removal of saved copies", async () => {
    const h = harness();
    await h.emit("session_start");
    const messages = [{ role: "system", content: "base", sections: { other: "kept" } }, { role: "system", content: "", sections: "damaged" }, { role: "system", content: "", sections: { [SECTION]: "old line" } }];
    const out = await h.emit("context_with_system", { messages });
    expect(JSON.stringify(out.messages)).not.toContain("old line");
    expect(out.messages[1]).toBe(messages[1]);
  });

  test("an empty slot in the message list does not stop the removal, and approved lines are not merged into damaged sections", async () => {
    const h = harness();
    await h.emit("session_start");
    const out = await h.emit("context_with_system", { messages: [null, { role: "system", content: "", sections: { [SECTION]: "old line" } }] });
    expect(JSON.stringify(out.messages)).not.toContain("old line");
    await h.run("hud", "add keep this");
    await h.run("hud", "send");
    const damaged = [{ role: "system", content: "base", sections: "abc" }, { role: "system", content: "", sections: { [SECTION]: "old line" } }];
    const next = await h.emit("context_with_system", { messages: damaged });
    expect(next.messages[0]).toBe(damaged[0]);
    expect(JSON.stringify(next.messages)).not.toContain("old line");
  });

  test("with no UI, nothing approves Memory", async () => {
    const h = harness([], { hasUI: false });
    await h.emit("session_start");
    await h.run("hud", "add x");
    await h.run("hud", "send");
    expect(await h.memory()).toBeUndefined();
  });

  test("a Send replaces the lines of the Send before it", async () => {
    const { h } = await sent();
    h.entries.push({ type: "custom", customType: TYPE, data: { k: "draft", lines: ["new line"] } });
    await h.emit("session_tree");
    expect(await h.memory()).toContain("- keep this");
    await h.run("hud", "send");
    const text = await h.memory(OLD_COPY);
    expect(text).toContain("- new line");
    expect(text).not.toContain("keep this");
    expect(strip(h)).toContain("Memory approved");
  });

  test("Send is offered only with lines to send, and withdraw only with lines to withdraw", async () => {
    const { h } = await sent();
    h.entries.push({ type: "custom", customType: TYPE, data: { k: "draft", lines: [] } });
    await h.emit("session_tree");
    await h.run("hud", "");
    expect(h.asked.at(-1)).not.toContain("Send Memory to the agent");
    expect(h.asked.at(-1)).toContain("Withdraw approved Memory");
    await h.run("hud", "withdraw");
    await h.run("hud", "");
    expect(h.asked.at(-1)).not.toContain("Withdraw approved Memory");
    const before = h.entries.length;
    await h.run("hud", "withdraw");
    expect(h.notes.at(-1)).toBe("No Memory is approved in this window.");
    await h.run("hud", "send");
    expect(h.notes.at(-1)).toBe("Memory is empty.");
    expect(h.entries).toHaveLength(before);
  });

  test("a full Memory is refused before the editor opens", async () => {
    const h = harness([], { picks: ["Review Log"] });
    await h.emit("session_start");
    await h.run("log", "a thought");
    for (let i = 0; i < 20; i++) await h.run("hud", `add line ${i}`);
    let opened = 0;
    Object.assign(h.ctx.ui, { editor: async () => { opened++; return "lost work"; } });
    await h.run("hud", "");
    expect(opened).toBe(0);
    expect(h.asked).toHaveLength(1);
    expect(h.notes.at(-1)).toBe("Memory keeps at most 20 lines.");
  });

  test("the withdrawal question names the action, shows the approved lines and says the draft stays", async () => {
    const { h } = await sent();
    const asked: string[][] = [];
    Object.assign(h.ctx.ui, { confirm: async (...a: string[]) => { asked.push(a); return false; } });
    await h.run("hud", "withdraw");
    expect(asked).toEqual([["Withdraw Memory", "Stop adding approved Memory to this window's requests? Your draft stays.\n\nkeep this"]]);
  });

  test("/hud completes withdraw", () => {
    expect(harness().completions.get("hud")!("w")).toEqual([{ value: "withdraw", label: "withdraw" }]);
    // A fully typed word offers nothing, so one Enter runs the command.
    for (const typed of ["send", "withdraw", "observer off"]) expect(harness().completions.get("hud")!(typed)).toEqual([]);
  });
});

describe("Review Log", () => {
  const drafts = (h: ReturnType<typeof harness>) => h.entries.filter((e) => e.data?.k === "draft");
  const reviewing = async (editor: (h: ReturnType<typeof harness>) => Promise<string | undefined>) => {
    const h = harness([], { picks: ["Review Log", "1."] });
    await h.emit("session_start");
    await h.run("log", "a thought");
    Object.assign(h.ctx.ui, { editor: () => editor(h) });
    return h;
  };

  test("the menu offers it only when the Log holds a thought", async () => {
    const h = harness();
    await h.emit("session_start");
    await h.run("hud", "");
    expect(h.asked.at(-1)).not.toContain("Review Log and draft Memory");
    await h.run("log", "a thought");
    await h.run("hud", "");
    expect(h.asked.at(-1)).toContain("Review Log and draft Memory");
  });

  test("a branch change while choosing opens no editor", async () => {
    let opened = 0;
    const h = await reviewing(async () => { opened++; return "late"; });
    const select = h.ctx.ui.select;
    h.ctx.ui.select = async (title: string, options: string[]) => {
      const pick = await select(title, options);
      if (title.startsWith("Choose a thought")) await h.emit("session_tree");
      return pick;
    };
    await h.run("hud", "");
    expect(h.asked).toHaveLength(2);
    expect(opened).toBe(0);
  });

  test("a branch change while editing saves nothing", async () => {
    const h = await reviewing(async (h) => { await h.emit("session_tree"); return "late"; });
    await h.run("hud", "");
    expect(h.asked).toHaveLength(2);
    expect(drafts(h)).toEqual([]);
  });

  test("an edit left empty or cancelled saves nothing", async () => {
    for (const text of ["  ", undefined]) {
      let opened = 0;
      const h = await reviewing(async () => { opened++; return text; });
      await h.run("hud", "");
      expect(opened).toBe(1);
      expect(drafts(h)).toEqual([]);
    }
  });

  test("a Memory that fills during the edit stays at its limit and says so", async () => {
    const h = await reviewing(async (h) => {
      for (let i = 0; i < 20; i++) await h.run("hud", `add line ${i}`);
      return "one too many";
    });
    await h.run("hud", "");
    expect(drafts(h).at(-1).data.lines).toHaveLength(20);
    expect(h.notes.at(-1)).toBe("Memory filled while you were editing. Nothing added.");
  });
});

const PI = "@earendil-works/pi-coding-agent";

test("when Pi's dialog does not load, a Send is refused and a Withdraw asks the short question", async () => {
  mock.module(PI, () => ({ ExtensionSelectorComponent: undefined })); // named, so a later mock can replace it
  const h = harness();
  const asked: string[] = [];
  Object.assign(h.ctx, { mode: "tui" });
  Object.assign(h.ctx.ui, { confirm: async (_: string, q: string) => (asked.push(q), true) });
  await h.run("hud", "add a line");
  await h.run("hud", "send");
  expect(h.notes.at(-1)).toBe("Not sent. Pi's dialog did not load.");
  expect(asked).toEqual([]);
  expect(await h.memory()).toBeUndefined();

  Object.assign(h.ctx, { mode: "print" });
  await h.run("hud", "send");
  expect(await h.memory()).toContain("- a line");
  asked.length = 0;
  Object.assign(h.ctx, { mode: "tui" });
  await h.run("hud", "withdraw");
  expect(asked).toEqual(["Stop adding approved Memory (1 line) to this window's requests? Your draft stays."]);
  expect(await h.memory()).toBeUndefined();
});

/** Pi's dialog, faked: the title's lines, then one row for each choice. Enter takes the first choice. */
class Dialog {
  constructor(private title: string, private options: string[], private pick: (o: string) => void, private cancel: () => void) {}
  render = () => [...this.title.split("\n"), ...this.options];
  handleInput = (key: string) => (key === "\r" ? this.pick(this.options[0]!) : this.cancel());
  invalidate() {}
}
/** Opens the HUD's question in a window of `rows`, keeps what it draws, and presses `key`. */
const answer = (open: any, rows: number, drawn: string[], key = "\r") => new Promise((done) => {
  const question = open({ terminal: { rows, columns: 80 } }, undefined, undefined, done);
  question.focused = true;
  drawn.push(question.render(80).join("\n"));
  question.handleInput(key);
});
const tui = () => ({ wrapTextWithAnsi: (t: string, w: number) => t.split("\n").flatMap((l) => l.match(new RegExp(`.{1,${w}}`, "g")) ?? [""]) });

test("the panel stays hidden while a HUD dialog is open, and is shown after it", async () => {
  mock.module("@earendil-works/pi-tui", tui);
  mock.module(PI, () => ({ ExtensionSelectorComponent: Dialog }));
  const h = harness();
  let overlay: any;
  let question: (open: any) => Promise<unknown> = async (open) => (during.push(["question", overlay.visible()]), answer(open, 40, []));
  const during: Array<[string, boolean]> = [];
  const seen = <T>(dialog: string, answer?: T) => async () => (during.push([dialog, overlay.visible()]), answer);
  Object.assign(h.ctx, { mode: "tui" });
  Object.assign(h.ctx.ui, {
    // Only the panel leaves the keys with the prompt.
    custom: (open: any, o: any) => typeof o.overlayOptions === "function" ? ((overlay = o.overlayOptions()), new Promise(() => {})) : question(open),
    select: seen("select"), confirm: seen("confirm", true), input: seen("input"),
  });
  await h.run("hud", "add a line to read before approving");
  await h.run("hud", "");
  await h.run("hud", "send");
  await h.run("hud", "withdraw");
  await h.run("log", "");
  expect(during).toEqual([["select", false], ["question", false], ["question", false], ["input", false]]);
  expect(overlay.visible()).toBe(true);

  // A dialog left open when the branch changes does not keep the panel hidden.
  question = () => new Promise(() => {});
  void h.run("hud", "send");
  await Bun.sleep(0);
  expect(overlay.visible()).toBe(false);
  await h.emit("session_tree");
  expect(overlay.visible()).toBe(true);
});

test("a window too short to show every line cannot approve Memory, and never blocks a withdrawal", async () => {
  mock.module(PI, () => ({ ExtensionSelectorComponent: Dialog }));
  const h = harness();
  const drawn: string[] = [];
  let rows = 0;
  let key = "\r";
  Object.assign(h.ctx, { mode: "tui" });
  // The inline dialog would say yes, so only the overlay can keep these counts right.
  Object.assign(h.ctx.ui, { custom: (open: any) => answer(open, rows, drawn, key), confirm: async () => true });
  const approved = async () => ((await h.memory()) ?? "").split("\n").filter((l) => l.startsWith("- ")).length;
  for (let i = 0; i < 20; i++) await h.run("hud", `add line ${i}`);

  rows = 24; // one short of the title, the question, a blank, 20 lines and two choices
  await h.run("hud", "send");
  expect(drawn.at(-1)).toBe("Send Memory\nNot sent. This window is too short to show every line. Make it taller, or close this and shorten the draft.\nClose");
  expect(await approved()).toBe(0);

  rows = 25;
  key = "\x1b";
  await h.run("hud", "send");
  expect(drawn.at(-1)).toContain("- line 0\n");
  expect(drawn.at(-1)).toEndWith("- line 19\nYes\nNo");
  expect(await approved()).toBe(0);
  key = "\r";
  await h.run("hud", "send");
  expect(await approved()).toBe(20);

  rows = 24;
  await h.run("hud", "withdraw");
  expect(drawn.at(-1)).toBe("Withdraw Memory\nStop adding approved Memory (20 lines) to this window's requests? Your draft stays.\nYes\nNo");
  expect(await approved()).toBe(0);
});

test("a Withdraw with nothing approved in this window asks no question", async () => {
  mock.module(PI, () => ({ ExtensionSelectorComponent: Dialog }));
  const h = harness();
  const drawn: string[] = [];
  Object.assign(h.ctx, { mode: "tui" });
  Object.assign(h.ctx.ui, { custom: (open: any) => answer(open, 5, drawn) });
  await h.emit("session_start");
  await h.run("hud", "withdraw");
  expect(drawn).toEqual([]);
  expect(h.notes.at(-1)).toBe("No Memory is approved in this window.");
});
