import { mock, afterAll, describe, expect, test } from "bun:test";
import { appendFileSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import extension, { readMode, settingsPath, STRIP_PROMPTS } from "./index";

// The observer setting is read from Pi's agent dir; keep the owner's real one out of the tests.
const agentDir = mkdtempSync(join(tmpdir(), "binnacle-hud-agent-"));
process.env.PI_CODING_AGENT_DIR = agentDir;
afterAll(() => rmSync(agentDir, { recursive: true, force: true }));
import { REVIEW_EVERY } from "./observer";
import { SECTION, TYPE } from "./state";

type Handler = (...args: any[]) => any;

/** Pi's extension surface, faked: entries land in one branch, and the model answers from `replies`. */
function harness(replies: string[] = [], opts: { idle?: boolean; refuseSteer?: boolean; hasUI?: boolean; picks?: string[]; duringCall?: (call: number) => void } = {}) {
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
    appendEntry: (customType: string, data: unknown) => entries.push({ type: "custom", customType, data, id: `c${++n}` }),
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
  return { emit, run, say, turns, start, entries, sent, requests, notes, widgets, ctx, asked, completions };
}

const tagged = (text?: string) => `<${SECTION}>\n${text}\n</${SECTION}>`;
const NOTE = (extra = {}) => JSON.stringify({ tag: "heads-up", note: "The agent skipped the migration test.", details: "**Skipped**\n- why", evidence: "working on the migration", agentKnows: false, ...extra });

describe("Log", () => {
  test("/log keeps the thought as a session entry", async () => {
    const h = harness();
    await h.emit("session_start");
    await h.run("log", "call the bank");
    expect(h.entries.at(-1)).toMatchObject({ customType: TYPE, data: { k: "thought", text: "call the bank" } });
  });
});

describe("Memory", () => {
  test("a draft does not reach the system prompt; a Send does", async () => {
    const h = harness();
    await h.emit("session_start");
    await h.run("hud", "add use bun for tests");
    expect((await h.start()).sections[SECTION]).toBeUndefined();
    await h.run("hud", "send");
    expect((await h.start()).sections[SECTION]).toContain("- use bun for tests");
  });
  test("Send needs the confirmation", async () => {
    const h = harness();
    h.ctx.ui.confirm = async () => false;
    await h.emit("session_start");
    await h.run("hud", "add x");
    await h.run("hud", "send");
    expect((await h.start()).sections[SECTION]).toBeUndefined();
  });
  test("an empty Send removes the section", async () => {
    const h = harness();
    await h.emit("session_start");
    await h.run("hud", "add x");
    await h.run("hud", "send");
    h.entries.push({ type: "custom", customType: TYPE, data: { k: "draft", lines: [] } });
    await h.emit("session_tree");
    await h.run("hud", "send");
    const event = { messageType: "user", systemPromptOptions: { sections: { [SECTION]: "stale" } as Record<string, string> } };
    await h.emit("before_agent_start", event);
    expect(event.systemPromptOptions.sections[SECTION]).toBeUndefined();
  });
  test("delivery is recorded only when a request carries the snapshot", async () => {
    const h = harness();
    await h.emit("session_start");
    await h.run("hud", "add x");
    await h.run("hud", "send");
    await h.emit("context_with_system", { messages: [{ role: "system", sections: {} }] });
    expect(h.entries.some((e) => e.data?.k === "delivered")).toBe(false);
    const { sections } = await h.start();
    await h.emit("context_with_system", { messages: [{ role: "system", sections }] });
    expect(h.entries.filter((e) => e.data?.k === "delivered").length).toBe(1);
    await h.emit("context_with_system", { messages: [{ role: "system", sections }] });
    expect(h.entries.filter((e) => e.data?.k === "delivered").length).toBe(1);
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
  test("a note cannot ground itself on an earlier note", async () => {
    const first = "The agent skipped the migration test.";
    const h = harness([NOTE(), NOTE({ note: "Another thing entirely happened here.", evidence: first })]);
    await h.emit("session_start");
    await h.turns(REVIEW_EVERY * 2);
    expect(h.requests).toHaveLength(2);
    expect(JSON.stringify(h.requests[1])).toContain(first); // it is in <already_raised>, which is not the record
    expect(h.entries.filter((e) => e.data?.k === "note")).toHaveLength(1);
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
    expect(readMode(settingsPath())).toBe("forward");
    await h.run("hud", "observer loud");
    expect(readMode(settingsPath())).toBe("forward");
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
  const raise = async (picks: string[], idle = true) => {
    const h = harness([NOTE()], { picks, idle });
    await h.emit("session_start");
    await h.run("hud", "observer panel");
    await h.turns(REVIEW_EVERY);
    await h.run("hud", "");
    await h.run("hud", "observer forward");
    return h;
  };
  const how = (h: any) => h.entries.filter((e: any) => e.data?.k === "how").map((e: any) => e.data.how);
  const marks = (h: any) => h.entries.filter((e: any) => e.data?.k === "mark").map((e: any) => e.data.mark);

  test("send reaches the agent now: steers a busy run, starts a turn on an idle one", async () => {
    const h = await raise(["1.", "Send"]);
    expect(h.sent).toHaveLength(1);
    expect(h.sent[0]!.options).toEqual({ deliverAs: "steer", triggerTurn: true });
    expect(h.sent[0]!.message.content).toContain("The agent skipped the migration test.");
    expect(how(h)).toEqual(["you sent it"]);
    expect(marks(h)).toEqual(["read", "useful"]);
  });
  test("a sent note offers no second send", async () => {
    const h = await raise(["1.", "Send"]);
    // a sent note is closed (marked useful), so the menu no longer lists it
    await h.run("hud", "");
    expect(h.asked.at(-1)!.some((o: string) => o.startsWith("1."))).toBe(false);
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
    const { h, notes, stale } = await run([NOTE(), '{"holds": false, "why": "Fixed it: the test no longer names the county."}'], true);
    expect(h.requests).toHaveLength(2);
    expect(h.requests[1].messages[0].content[0].text).toContain("Fixed it");
    expect(notes).toHaveLength(0);
    expect(stale[0].data.why).toContain("Fixed it");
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
  expect(h.entries.at(-1).data.lines).toEqual(["reviewed"]);
  expect(h.widgets.at(-1)?.[0]).toContain("draft changed");
  expect((await h.start()).sections[SECTION]).not.toContain("still drafting");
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
  expect(h.entries.some(e => e.data?.k === "approve")).toBe(false);
});

test("removing one of two identical Memory lines preserves its sibling", async () => {
  const h = harness([], { picks: ["Remove a Memory line", "2."] });
  await h.emit("session_start");
  await h.run("hud", "add duplicate");
  await h.run("hud", "add duplicate");
  await h.run("hud", "");
  expect(h.entries.at(-1).data.lines).toEqual(["duplicate"]);
});

test("a delayed observer reply after off leaves no note or cursor", async () => {
  const h = harness([NOTE()], { duringCall: () => { void h.run("hud", "observer off"); } });
  await h.emit("session_start");
  await h.run("hud", "observer panel");
  await h.turns(REVIEW_EVERY);
  expect(h.requests).toHaveLength(1);
  expect(h.entries.filter(e => ["reviewed", "note"].includes(e.data?.k))).toHaveLength(0);
});

test("a request holding superseded Memory goes out with the approved text", async () => {
  const h = harness();
  await h.emit("session_start");
  await h.run("hud", "add task");
  await h.run("hud", "send");
  const { sections } = await h.start();
  const approved = sections[SECTION];
  sections[SECTION] += " that was superseded";
  const out = await h.emit("context_with_system", { messages: [{ role: "system", sections }] });
  expect(out?.messages[0].sections[SECTION]).toBe(tagged(approved));
  expect(h.entries.filter(e => e.data?.k === "delivered")).toHaveLength(1);
});

test("only the newest Memory copy stays, and nothing else in the request changes", async () => {
  const h = harness();
  await h.emit("session_start");
  const untouched = [{ role: "system", content: "base", sections: { other: "kept" } }, { role: "user", content: "hi" }];
  expect(await h.emit("context_with_system", { messages: untouched })).toBeUndefined();
  await h.run("hud", "add keep this");
  await h.run("hud", "send");
  const { sections } = await h.start();
  const messages = [
    { role: "system", content: "base", sections: { [SECTION]: "old A", other: "kept" }, toolsAdded: [{ name: "bash" }] },
    { role: "user", content: "old A is quoted here" },
    { role: "system", content: "", sections: { [SECTION]: "old B" }, toolsRemoved: [{ name: "read" }] },
    { role: "system", content: "", sections: { [SECTION]: "old C", later: null } },
  ];
  const before = structuredClone(messages);
  const out = await h.emit("context_with_system", { messages });
  expect(messages).toEqual(before);
  expect(out?.messages).toEqual([
    { role: "system", content: "base", sections: { other: "kept" }, toolsAdded: [{ name: "bash" }] },
    messages[1],
    { role: "system", content: "", sections: {}, toolsRemoved: [{ name: "read" }] },
    { role: "system", content: "", sections: { [SECTION]: tagged(sections[SECTION]), later: null } },
  ]);
});

test("a failed observer settings write keeps the effective mode and reports it", async () => {
  const h = harness();
  await h.emit("session_start");
  await h.run("hud", "observer off");
  const dir = process.env.PI_CODING_AGENT_DIR;
  process.env.PI_CODING_AGENT_DIR = settingsPath(); // a file cannot contain another settings file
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
  expect(h.entries.some(e => e.data?.how === "sent with your message")).toBe(true);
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
  expect(h.entries.find(e => e.data?.k === "note").data.note.how).toBe("waits for your next message");
  expect((await h.start()).result.message.content).toContain("skipped the migration test");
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
  expect((await h.start()).sections[SECTION]).toBeUndefined();
  await h.run("hud", "");
  expect((await h.start()).sections[SECTION]).toContain("approved wording");
  expect((await h.start()).sections[SECTION]).not.toContain("private thought");
  await h.run("hud", "");
  expect((await h.start()).sections[SECTION]).toBeUndefined();
  expect(h.entries.filter(e => e.data.k === "draft").at(-1).data.lines).toEqual(["approved wording"]);
});

describe("withdrawal feedback", () => {
  const sent = async (picks: string[] = []) => {
    const h = harness([], { picks });
    await h.emit("session_start");
    await h.run("hud", "add keep this");
    await h.run("hud", "send");
    const { sections } = await h.start();
    const carrying = { messages: [{ role: "system", sections: { ...sections } }] };
    await h.emit("context_with_system", carrying);
    return { h, carrying };
  };
  const strip = (h: ReturnType<typeof harness>) => h.widgets.at(-1)!.join(" ");
  const delivered = (h: ReturnType<typeof harness>) => h.entries.filter((e) => e.data?.k === "delivered").length;

  test("the next request after a withdrawal goes out without the lines", async () => {
    const { h, carrying } = await sent();
    expect(strip(h)).toContain("Memory added to a request");
    await h.run("hud", "withdraw");
    expect(h.notes.at(-1)).toBe("Withdrawn. Not saved to a file: none exists for this session. The next request Pi prepares leaves the lines out.");
    expect(strip(h)).toContain("Memory withdrawn");
    expect(delivered(h)).toBe(1);
    const out = await h.emit("context_with_system", carrying);
    expect(out?.messages.map((m: any) => m.sections)).toEqual([{}]);
    expect(delivered(h)).toBe(2);
    expect(strip(h)).toContain("Memory withdrawn");
    const patched = { messages: [...carrying.messages, { role: "system", sections: { [SECTION]: null } }] };
    const later = await h.emit("context_with_system", patched);
    expect(later?.messages.map((m: any) => m.sections)).toEqual([{}, {}]);
    expect(delivered(h)).toBe(2);
  });

  test("a receipt that cannot be saved is tried again, and the request still goes out without the lines", async () => {
    const { h, carrying } = await sent();
    await h.run("hud", "withdraw");
    const save = h.entries.push;
    h.entries.push = () => { throw new Error("the disk is full"); };
    const out = await h.emit("context_with_system", carrying).catch(() => carrying); // after an error, Pi sends what it had
    h.entries.push = save;
    expect(out?.messages.map((m: any) => m.sections)).toEqual([{}]);
    expect(delivered(h)).toBe(1);
    await h.emit("context_with_system", carrying);
    expect(delivered(h)).toBe(2);
    expect(strip(h)).toContain("Memory withdrawn");
  });

  test("a Send or withdrawal that Pi refuses to save keeps Memory out, and trying again works after the clock moves back", async () => {
    const clock = Date.now;
    try {
      for (const [command, text] of [["withdraw", "Your withdrawal could"], ["send", "Your Send could"]] as const) {
        const { h } = await sent();
        expect((await h.start()).sections[SECTION]).toContain("- ");
        await h.run("hud", "add a newer line");
        const save = h.entries.push;
        h.entries.push = () => { throw new Error("the disk is full"); };
        Date.now = () => clock() + 60_000;
        await h.run("hud", command).catch(() => {}); // Pi shows only the error itself
        Date.now = clock;
        h.entries.push = save;
        const notice = h.notes.at(-1);
        await h.emit("session_tree");
        expect((await h.start()).sections[SECTION]).toBeUndefined();
        expect(notice).toStartWith(text);
        expect(notice).toContain("the disk is full");
        await h.run("hud", command);
        expect((await h.start()).sections[SECTION]?.includes("a newer line") ?? false).toBe(command === "send");
        expect(h.notes.at(-1)).toStartWith(command === "send" ? "Approved." : "Withdrawn.");
        // Another session's decision is not held back by this one's.
        h.entries.length = 0;
        h.say("user", "another session");
        h.entries.push({ type: "custom", customType: TYPE, data: { k: "approve", lines: ["its own line"], at: 1 } });
        await h.emit("session_start");
        expect((await h.start()).sections[SECTION]).toContain("its own line");
      }
    } finally {
      Date.now = clock;
    }
  });

  test("a decision that Pi saves before it reports an error applies", async () => {
    const { h } = await sent();
    await h.run("hud", "add a newer line");
    const save = h.entries.push;
    // An error can also come after the record is saved, and then the new decision applies.
    for (const [command, text, kept] of [["send", "Approved.", true], ["withdraw", "Withdrawn.", false]] as const) {
      h.entries.push = (e: unknown) => { save.call(h.entries, e); throw new Error("the disk is full"); };
      await h.run("hud", command).catch(() => {});
      h.entries.push = save;
      expect((await h.start()).sections[SECTION]?.includes("a newer line") ?? false).toBe(kept);
      expect(h.notes.at(-1)).toStartWith(text);
    }
  });

  test("a withdrawal with no section in the request is recorded", async () => {
    const h = harness();
    await h.emit("session_start");
    await h.run("hud", "add keep this");
    await h.run("hud", "send");
    await h.run("hud", "withdraw");
    await h.emit("context_with_system", { messages: [] });
    expect(delivered(h)).toBe(1);
  });

  test("a Send after a withdrawal in one run never brings the withdrawn lines back", async () => {
    const { h, carrying } = await sent();
    await h.run("hud", "withdraw");
    h.entries.push({ type: "custom", customType: TYPE, data: { k: "draft", lines: ["new line"] } });
    await h.emit("session_tree");
    await h.run("hud", "send");
    const removed = { messages: [...carrying.messages, { role: "system", sections: { [SECTION]: null } }] };
    const waiting = await h.emit("context_with_system", removed);
    expect(waiting?.messages.map((m: any) => m.sections)).toEqual([{}, {}]);
    expect(delivered(h)).toBe(1);
    const out = await h.emit("context_with_system", carrying);
    expect(out?.messages[0].sections[SECTION]).toContain("new line");
    expect(out?.messages[0].sections[SECTION]).not.toContain("keep this");
    expect(delivered(h)).toBe(2);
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
    expect(h.notes.at(-1)).toBe("No approved Memory to withdraw.");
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
    expect(asked).toEqual([["Withdraw Memory", "Remove approved Memory from future prompts? Your draft stays.\n\nkeep this"]]);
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
  const approvals = () => h.entries.filter((e) => e.data?.k === "approve").map((e) => e.data.lines);
  await h.run("hud", "add a line");
  await h.run("hud", "send");
  expect(h.notes.at(-1)).toBe("Not sent. Pi's dialog did not load.");
  expect([asked, approvals()]).toEqual([[], []]);

  h.entries.push({ type: "custom", customType: TYPE, data: { k: "approve", lines: ["a line"], at: 1 } });
  await h.run("hud", "withdraw");
  expect(asked).toEqual(["Remove all approved Memory for this session (1 line) from future prompts? Your draft stays."]);
  expect(approvals().at(-1)).toEqual([]);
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
  // The inline dialog would say yes, so only the overlay can keep these approvals right.
  Object.assign(h.ctx.ui, { custom: (open: any) => answer(open, rows, drawn, key), confirm: async () => true });
  const approvals = () => h.entries.filter((e) => e.data?.k === "approve").map((e) => e.data.lines.length);
  for (let i = 0; i < 20; i++) await h.run("hud", `add line ${i}`);

  rows = 24; // one short of the title, the question, a blank, 20 lines and two choices
  await h.run("hud", "send");
  expect(drawn.at(-1)).toBe("Send Memory\nNot sent. This window is too short to show every line. Make it taller, or close this and shorten the draft.\nClose");
  expect(approvals()).toEqual([]);

  rows = 25;
  key = "\x1b";
  await h.run("hud", "send");
  expect(drawn.at(-1)).toContain("- line 0\n");
  expect(drawn.at(-1)).toEndWith("- line 19\nYes\nNo");
  expect(approvals()).toEqual([]);
  key = "\r";
  await h.run("hud", "send");
  expect(approvals()).toEqual([20]);

  rows = 24;
  await h.run("hud", "withdraw");
  expect(drawn.at(-1)).toBe("Withdraw Memory\nRemove all approved Memory for this session (20 lines) from future prompts? Your draft stays.\nYes\nNo");
  expect(approvals()).toEqual([20, 0]);
});

test("the short Withdraw question gives no line count when this window has no approved lines", async () => {
  mock.module(PI, () => ({ ExtensionSelectorComponent: Dialog }));
  const dir = mkdtempSync(join(tmpdir(), "hud-short-"));
  try {
    const h = harness();
    const drawn: string[] = [];
    Object.assign(h.ctx, { mode: "tui" });
    Object.assign(h.ctx.sessionManager, { getSessionFile: () => dir }); // reading a directory fails
    Object.assign(h.ctx.ui, { custom: (open: any) => answer(open, 5, drawn) });
    await h.emit("session_start");
    await h.run("hud", "withdraw");
    expect(drawn).toEqual(["Withdraw Memory\nRemove all approved Memory for this session from future prompts? Your draft stays.\nYes\nNo"]);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

describe("one session open in two windows", () => {
  const dir = mkdtempSync(join(tmpdir(), "hud-two-"));
  afterAll(() => rmSync(dir, { recursive: true, force: true }));
  const approve = (lines: string[], at: number) => ({ type: "custom", customType: TYPE, data: { k: "approve", lines, at } });
  const line = (e: unknown) => `${JSON.stringify(e)}\n`;
  const request = (h: ReturnType<typeof harness>) =>
    h.emit("context_with_system", { messages: [{ role: "system", sections: { [SECTION]: "from this run" } }] }).then((out: any) => out.messages[0].sections[SECTION] as string | undefined);
  /** This window loaded one approval. The file can move on without it. */
  const open = async (name: string) => {
    const h = harness();
    const file = join(dir, name);
    h.entries.push(approve(["old line"], 1));
    h.say("user", "hello");
    Object.assign(h.ctx.sessionManager, { getSessionFile: () => file });
    return { h, file };
  };

  test("a withdrawal saved by the other window stops this window's requests, even mid-run", async () => {
    const { h, file } = await open("withdraw.jsonl");
    writeFileSync(file, line(approve(["old line"], 1)));
    await h.emit("session_start");
    expect(await request(h)).toContain("old line");
    appendFileSync(file, line(approve([], 2)));
    expect(await request(h)).toBeUndefined();
    expect((await h.start()).sections[SECTION]).toBeUndefined();
    expect(h.widgets.at(-1)?.join(" ") ?? "").not.toContain("Memory added");
  });

  test("a Withdraw here shows and withdraws the lines the other window approved", async () => {
    const { h, file } = await open("newer.jsonl");
    writeFileSync(file, line(approve(["old line"], 1)));
    await h.emit("session_start");
    appendFileSync(file, line(approve(["newer line"], 2)));
    let question = "";
    Object.assign(h.ctx.ui, { confirm: async (_: string, q: string) => ((question = q), false) });
    await h.run("hud", "withdraw");
    expect(question).toContain("newer line");
    expect(question).not.toContain("old line");
  });

  const torn = '{"type":"custom","data":{"k":"del';
  const withdrawal = line(approve([], 3));
  test("a session not saved yet uses this window's records, and a damaged record that holds no decision changes nothing", async () => {
    const { h, file } = await open("damaged.jsonl");
    await h.emit("session_start");
    expect(await request(h)).toContain("old line");
    writeFileSync(file, line(approve(["saved line"], 2)) + torn + line({ type: "message" }));
    expect(await request(h)).toContain("saved line");
  });

  test.each([
    ["cut short", withdrawal.slice(0, 60)],
    ["joined to a torn record", torn + withdrawal],
    ["joined, with an unrelated record after it", torn + withdrawal + line({ type: "message", args: { approve: true } })],
  ])("a saved withdrawal that is %s keeps Memory out until the next decision", async (name, tail) => {
    const { h, file } = await open(`${name}.jsonl`);
    writeFileSync(file, line(approve(["saved line"], 2)) + tail);
    await h.emit("session_start");
    expect(await request(h)).toBeUndefined();
    expect((await h.start()).sections[SECTION]).toBeUndefined();
    expect(h.notes.filter((n) => n.includes("could not be confirmed"))).toHaveLength(1);
    appendFileSync(file, (tail.endsWith("\n") ? "" : "\n") + line(approve(["newer line"], 4)));
    expect(await request(h)).toContain("newer line");
  });

  test.each(["withdraw", "send"])("while the latest decision cannot be read, /hud %s can withdraw lines this window never loaded", async (command) => {
    const { h, file } = await open(`unseen ${command}.jsonl`);
    h.entries.length = 0;
    writeFileSync(file, line(approve(["newer line"], 2)) + torn);
    await h.emit("session_start");
    const asked: string[] = [];
    Object.assign(h.ctx.ui, { confirm: async (_: string, q: string) => (asked.push(q), true) });
    await h.run("hud", command);
    expect(asked).toHaveLength(1);
    expect(asked[0]).not.toContain("undefined");
    expect(h.entries.at(-1)!.data).toMatchObject({ k: "approve", lines: [] });
  });

  test("a file that cannot be read keeps Memory out of requests, says so once, and still allows Withdraw", async () => {
    const { h } = await open("unused.jsonl");
    await h.emit("session_start");
    expect(await request(h)).toContain("old line");
    Object.assign(h.ctx.sessionManager, { getSessionFile: () => dir }); // reading a directory fails
    expect(await request(h)).toBeUndefined();
    expect((await h.start()).sections[SECTION]).toBeUndefined();
    expect(h.notes.filter((n) => n.includes("could not be confirmed"))).toHaveLength(1);
    expect(h.widgets.at(-1)?.join(" ")).toContain("Memory left out");
    let asked = 0;
    Object.assign(h.ctx.ui, { confirm: async () => (asked++, true) });
    await h.run("hud", "withdraw");
    expect(asked).toBe(1);
    expect(h.entries.at(-1).data).toMatchObject({ k: "approve", lines: [] });
  });

  test("a Send in the same millisecond as the other window's does not take over its receipt", async () => {
    const now = Date.now;
    Date.now = () => 1000;
    try {
      const { h, file } = await open("same-time.jsonl");
      const draft = { type: "custom", customType: TYPE, data: { k: "draft", lines: ["mine"] } };
      const other = approve(["other"], 1000);
      writeFileSync(file, line(approve(["old line"], 1)));
      h.entries.push(draft);
      await h.emit("session_start");
      Object.assign(h.ctx.ui, { confirm: async () => (appendFileSync(file, line(other)), true) });
      await h.run("hud", "send");
      expect(h.entries.at(-1).data.lines).toEqual(["mine"]);
      appendFileSync(file, line(h.entries.at(-1)));

      const second = harness();
      second.say("user", "hello");
      second.entries.push(other, { type: "custom", customType: TYPE, data: { k: "delivered", at: 1000, since: 1000 } }, draft);
      Object.assign(second.ctx.sessionManager, { getSessionFile: () => file });
      await second.emit("session_start");
      expect(second.widgets.at(-1)?.join(" ")).toContain("Memory approved");
    } finally {
      Date.now = now;
    }
  });

  test("the notice and status say whether the decision is in no file, was read from it, or could not be confirmed", async () => {
    const { h, file } = await open("notices.jsonl");
    await h.emit("session_start");
    await h.run("hud", "add old line");
    const said = async (command: string) => {
      await h.run("hud", command);
      return [h.notes.at(-1), h.widgets.at(-1)!.join(" ")];
    };
    const status = (text: string) => expect.stringContaining(text);
    expect(await said("withdraw")).toEqual(["Withdrawn. Not saved to a file: none exists for this session. The next request Pi prepares leaves the lines out.", status("Memory withdrawn")]);
    expect(await said("send")).toEqual(["Approved. Not saved to a file: none exists for this session. The next request Pi prepares can include these lines.", status("Memory approved")]);

    const push = h.entries.push;
    h.entries.push = (e: unknown) => (appendFileSync(file, line(e)), push.call(h.entries, e));
    writeFileSync(file, line(h.entries.at(-1)));
    expect(await said("withdraw")).toEqual(["Withdrawn. Saved to the session file. The next request Pi prepares leaves the lines out.", status("Memory withdrawn")]);
    expect(await said("send")).toEqual(["Approved. Saved to the session file. The next request Pi prepares can include these lines.", status("Memory approved")]);

    h.entries.push = push; // Pi returns, and nothing reaches the file
    expect(await said("withdraw")).toEqual([status("Your withdrawal could not be confirmed in the session file."), status("Memory left out")]);
    expect(await said("send")).toEqual([status("Your Send could not be confirmed in the session file."), status("Memory left out")]);
    expect(await request(h)).toBeUndefined();
    await h.run("hud", "");
    expect(h.asked.at(-1)).toContain("Withdraw approved Memory");
    expect(h.asked.at(-1)).toContain("Send Memory to the agent");
  });

  test("an older decision in the file does not replace this window's newer one", async () => {
    const { h, file } = await open("older.jsonl");
    writeFileSync(file, line(approve(["old line"], 1)));
    await h.emit("session_start");
    expect(await request(h)).toContain("old line");
    h.entries.push(approve([], 3)); // Pi accepted it, and the file does not have it
    expect(await request(h)).toBeUndefined();
    expect((await h.start()).sections[SECTION]).toBeUndefined();
    appendFileSync(file, line(approve(["newer line"], 4)));
    expect(await request(h)).toContain("newer line");
  });

  test("a reopened first save that stopped early keeps Memory out, even when its withdrawal cannot be saved", async () => {
    const { h, file } = await open("stopped.jsonl");
    h.entries.length = 1; // the Send, and no message
    writeFileSync(file, line(approve(["old line"], 1)));
    const save = h.entries.push;
    const saved = () => readFileSync(file, "utf-8").trim().split("\n").map((l) => JSON.parse(l).data).filter((d) => d.k === "approve").map((d) => d.lines);
    const full = () => { throw new Error("the disk is full"); };
    h.entries.push = full;
    await h.emit("session_start");
    expect(h.widgets.at(-1)!.join(" ")).toContain("Memory left out");
    h.entries.push = save;
    h.say("user", "after reopening");
    h.entries.push = full;
    expect((await h.start()).sections[SECTION]).toBeUndefined();
    expect(await request(h)).toBeUndefined();
    expect(saved()).toEqual([["old line"]]);
    expect(h.notes).toEqual([expect.stringContaining("could not be confirmed")]);
    rmSync(file); // a missing file must not look like a session that Pi has not saved yet
    expect(await request(h)).toBeUndefined();
    writeFileSync(file, line(approve(["old line"], 1)));
    h.entries.push = (e: unknown) => (appendFileSync(file, line(e)), save.call(h.entries, e));
    for (let n = 0; n < 2; n++) expect(await request(h)).toBeUndefined();
    expect(saved()).toEqual([["old line"], []]);
    expect(h.notes.slice(1)).toEqual([expect.stringContaining("Memory is withdrawn")]);
  });

  test("a withdrawal saved on opening but first read later is explained then", async () => {
    const { h, file } = await open("read-later.jsonl");
    h.entries.length = 1;
    writeFileSync(file, line(approve(["old line"], 1)));
    const push = h.entries.push;
    h.entries.push = (e: unknown) => (appendFileSync(file, line(e)), push.call(h.entries, e));
    Object.assign(h.ctx.sessionManager, { getSessionFile: () => dir }); // reading a directory fails
    await h.emit("session_start");
    expect(h.notes).toEqual([expect.stringContaining("could not be confirmed")]);
    Object.assign(h.ctx.sessionManager, { getSessionFile: () => file });
    for (let n = 0; n < 2; n++) expect(await request(h)).toBeUndefined();
    expect(h.notes.slice(1)).toEqual([expect.stringContaining("Memory is withdrawn")]);
  });

  test("a newer decision saved by another window ends the wait for that withdrawal", async () => {
    const { h, file } = await open("stopped-other.jsonl");
    h.entries.length = 1;
    writeFileSync(file, line(approve(["old line"], 1)));
    const save = h.entries.push;
    h.entries.push = () => { throw new Error("the disk is full"); };
    await h.emit("session_start");
    h.entries.push = save;
    appendFileSync(file, line(approve(["newer line"], 4)));
    expect(await request(h)).toContain("newer line");
    expect(h.notes.join()).not.toContain("Memory is withdrawn");
  });

  test("no receipt is saved while the file cannot be read, and one is saved once it can", async () => {
    const h = harness();
    let file: string | undefined = dir; // reading a directory fails
    h.entries.push(approve([], 1));
    Object.assign(h.ctx.sessionManager, { getSessionFile: () => file });
    await h.emit("session_start");
    const receipts = async () => {
      for (let i = 0; i < 3; i++) await h.emit("context_with_system", { messages: [] });
      return h.entries.filter((e) => e.data?.k === "delivered").length;
    };
    expect(await receipts()).toBe(0);
    file = undefined;
    expect(await receipts()).toBe(1);
  });
});
