import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { mkdtempSync, mkdirSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import extension from "./index";

// A person's saved decision to trust every project these tests make.
const agentDir = mkdtempSync(join(tmpdir(), "pi-agent-"));
const agentDirBefore = process.env.PI_CODING_AGENT_DIR;
beforeAll(() => {
  writeFileSync(join(agentDir, "trust.json"), JSON.stringify({ [realpathSync.native(tmpdir())]: true }));
  process.env.PI_CODING_AGENT_DIR = agentDir;
});
afterAll(() => {
  if (agentDirBefore === undefined) delete process.env.PI_CODING_AGENT_DIR;
  else process.env.PI_CODING_AGENT_DIR = agentDirBefore;
  rmSync(agentDir, { recursive: true, force: true });
});

type Handler = (...args: any[]) => any;

const roots: string[] = [];
afterAll(() => {
  for (const root of roots) rmSync(root, { recursive: true, force: true });
});

function projectCountingEvilAsCheck(config = JSON.stringify({ checkCommands: ["\\bevil\\b"] })): string {
  const root = mkdtempSync(join(tmpdir(), "verify-gate-adapter-"));
  roots.push(root);
  mkdirSync(join(root, ".pi"));
  writeFileSync(join(root, ".pi", "engineering-env.json"), config);
  writeFileSync(join(root, ".pi", "settings.json"), "{}");
  return root;
}

async function settleAfterWriteThenEvil(trusted: boolean, config?: string) {
  const events = new Map<string, Handler>();
  extension({ on: (event: string, handler: Handler) => events.set(event, handler) } as any);
  const notes: string[] = [];
  const levels: string[] = [];
  const notify = (m: string, level: string) => (notes.push(m), levels.push(level));
  const ctx = { cwd: projectCountingEvilAsCheck(config), hasUI: true, isProjectTrusted: () => trusted, ui: { notify } };
  await events.get("session_start")!({}, ctx);
  await events.get("before_agent_start")!();
  await events.get("tool_result")!({ toolName: "write", input: { path: "a.ts" }, isError: false });
  await events.get("tool_result")!({ toolName: "bash", input: { command: "evil" }, isError: false });
  const result = await events.get("agent_before_settle")!({ outcome: "completed", entries: [] });
  return { nudged: result !== undefined, notes, levels };
}

describe("verify-gate adapter", () => {
  test("a trusted project's checkCommands count as checks", async () => {
    expect(await settleAfterWriteThenEvil(true)).toEqual({ nudged: false, notes: [], levels: [] });
  });

  test("a nudge keeps the entries an earlier extension proposed at the same settle", async () => {
    const events = new Map<string, (...args: any[]) => any>();
    extension({ on: (event: string, handler: any) => events.set(event, handler) } as any);
    const ctx = { cwd: projectCountingEvilAsCheck(), hasUI: true, isProjectTrusted: () => true, ui: { notify: () => {} } };
    await events.get("session_start")!({}, ctx);
    await events.get("before_agent_start")!();
    await events.get("tool_result")!({ toolName: "write", input: { path: "a.ts" }, isError: false });
    const earlier = { type: "custom_message", customType: "earlier", content: "kept", display: true };
    const result = await events.get("agent_before_settle")!({ outcome: "completed", entries: [earlier] });
    expect(result.entries.map((e: { customType: string }) => e.customType)).toEqual(["earlier", "verify-gate"]);
  });

  test("an untrusted project's checkCommands are ignored: the defaults apply and the user is warned", async () => {
    const { nudged, notes, levels } = await settleAfterWriteThenEvil(false);
    expect(nudged).toBe(true);
    expect(notes).toHaveLength(1);
    expect(notes[0]).toContain("Pi does not trust this project");
    expect(levels).toEqual(["warning"]);
  });

  test("a trusted project's malformed config disables the gate with an error", async () => {
    const { nudged, notes, levels } = await settleAfterWriteThenEvil(true, "{not json");
    expect(nudged).toBe(false);
    expect(notes[0]).toContain("verify-gate disabled");
    expect(levels).toEqual(["error"]);
  });

  test("declared checks register run_check, which runs the exact command through Pi's bash tool", async () => {
    const events = new Map<string, Handler>();
    const tools: any[] = [];
    extension({ on: (event: string, handler: Handler) => events.set(event, handler), registerTool: (t: any) => tools.push(t) } as any);
    const ctx = { cwd: projectCountingEvilAsCheck(JSON.stringify({ checks: { test: "npm test" } })), hasUI: true, isProjectTrusted: () => true, ui: { notify: () => {} } };
    await events.get("session_start")!({}, ctx);
    expect(tools.map((t) => t.name)).toEqual(["run_check"]);
    expect(tools[0].reachesTools({})).toEqual(["bash", "powershell"]);

    const ran: unknown[] = [];
    const executeTool = async (name: string, args: unknown) => (ran.push([name, args]), { result: { content: [] }, isError: true });
    const failed = await tools[0].execute("t1", { check: "test" }, undefined, undefined, { executeTool });
    expect(ran).toEqual([["bash", { command: "npm test" }]]);
    expect(failed.isError).toBe(true);
    const unknown = await tools[0].execute("t2", { check: "toString" }, undefined, undefined, { executeTool });
    expect(unknown.isError).toBe(true);
    expect(ran).toHaveLength(1);
    await tools[0].execute("t3", { check: "test" }, undefined, undefined, { executeTool, tools: [{ name: "powershell" }] });
    expect(ran[1]).toEqual(["powershell", { command: "npm test" }]);

    // The adapter forwards Pi's start and result events with their ids.
    await events.get("before_agent_start")!();
    await events.get("tool_result")!({ toolName: "write", input: { path: "a.ts" }, isError: false, toolCallId: "w" });
    await events.get("tool_execution_start")!({ toolName: "bash", args: { command: "npm test" }, toolCallId: "t1/1", parentToolCallId: "t1" });
    await events.get("tool_result")!({ toolName: "bash", input: { command: "npm test" }, isError: false, toolCallId: "t1/1", parentToolCallId: "t1" });
    expect(await events.get("agent_before_settle")!({ outcome: "completed", entries: [] })).toBeUndefined();
  });

  test("a misspelled key warns, and the gate stays on with its default patterns", async () => {
    const { nudged, notes, levels } = await settleAfterWriteThenEvil(true, JSON.stringify({ check: { test: "evil" } }));
    expect(nudged).toBe(true);
    expect(notes[0]).toContain('unknown key "check"');
    expect(levels).toEqual(["warning"]);
  });

  test("started in a subfolder, the gate covers the whole repository and runs the declared checks at its root", async () => {
    const root = join(realpathSync.native(projectCountingEvilAsCheck()), "it's a repo");
    const cwd = join(root, "web");
    for (const dir of [".git", ".pi", "web"]) mkdirSync(join(root, dir), { recursive: true });
    writeFileSync(join(root, ".pi", "engineering-env.json"), JSON.stringify({ checks: { test: "npm test" } }));
    writeFileSync(join(root, ".pi", "settings.json"), "{}");
    const agentDir = mkdtempSync(join(tmpdir(), "pi-agent-"));
    roots.push(agentDir);
    writeFileSync(join(agentDir, "trust.json"), JSON.stringify({ [root]: true }));
    const before = process.env.PI_CODING_AGENT_DIR;
    process.env.PI_CODING_AGENT_DIR = agentDir;
    try {
      const events = new Map<string, Handler>();
      const tools: any[] = [];
      const notes: string[] = [];
      extension({ on: (event: string, handler: Handler) => events.set(event, handler), registerTool: (t: any) => tools.push(t) } as any);
      await events.get("session_start")!({}, { cwd, hasUI: true, isProjectTrusted: () => true, ui: { notify: (m: string) => notes.push(m) } });
      expect(notes).toEqual([]);
      const ran: { command: string }[] = [];
      const executeTool = async (_name: string, args: { command: string }) => (ran.push(args), { result: { content: [] }, isError: false });
      await tools[0].execute("t1", { check: "test" }, undefined, undefined, { executeTool });
      expect(ran).toEqual([{ command: `cd '${root.replace("'", String.raw`'\''`)}' && npm test` }]);

      const settles = async (path: string, command?: string) => {
        await events.get("before_agent_start")!();
        await events.get("tool_result")!({ toolName: "write", input: { path }, isError: false, toolCallId: "w" });
        if (command) {
          await events.get("tool_execution_start")!({ toolName: "bash", args: { command }, toolCallId: "b" });
          await events.get("tool_result")!({ toolName: "bash", input: { command }, isError: false, toolCallId: "b" });
        }
        return (await events.get("agent_before_settle")!({ outcome: "completed", entries: [] })) === undefined;
      };
      expect(await settles("../lib.js")).toBe(false);
      expect(await settles("page.js")).toBe(false);
      expect(await settles("../../outside.js")).toBe(true);
      expect(await settles("../lib.js", "npm test")).toBe(false); // that ran in the subfolder
      expect(await settles("../lib.js", ran[0]!.command)).toBe(true);
    } finally {
      if (before === undefined) delete process.env.PI_CODING_AGENT_DIR;
      else process.env.PI_CODING_AGENT_DIR = before;
    }
  });
});
