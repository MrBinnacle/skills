import { describe, expect, test } from "bun:test";
import { countEol, createEolGuard, isUniformConversion, kindOf, parseNameStatus, type EolGuardDeps } from "./eol";

const enc = (s: string) => new TextEncoder().encode(s);
const LF3 = "a\nb\nc\n";
const CRLF3 = "a\r\nb\r\nc\r\n";

describe("eol counting", () => {
  test("counts CRLF and bare LF separately", () => {
    expect(countEol(enc(LF3))).toEqual({ crlf: 0, lf: 3 });
    expect(countEol(enc(CRLF3))).toEqual({ crlf: 3, lf: 0 });
    expect(countEol(enc("a\r\nb\nc"))).toEqual({ crlf: 1, lf: 1 });
    expect(kindOf(countEol(enc("")))).toBe("none");
    expect(kindOf(countEol(enc("a\r\nb\n")))).toBe("mixed");
  });

  test("a uniform conversion is LF-only to CRLF-only or the reverse; mixed and same-kind are not", () => {
    expect(isUniformConversion(countEol(enc(LF3)), countEol(enc(CRLF3)))).toBe(true);
    expect(isUniformConversion(countEol(enc(CRLF3)), countEol(enc(LF3)))).toBe(true);
    expect(isUniformConversion(countEol(enc(LF3)), countEol(enc(LF3 + "d\n")))).toBe(false);
    // The stray-separator case belongs to a mixed-endings guard, not this one.
    expect(isUniformConversion(countEol(enc(LF3)), countEol(enc("a\r\nb\nc\n")))).toBe(false);
    expect(isUniformConversion(countEol(enc("")), countEol(enc(CRLF3)))).toBe(false);
  });
});

function fakeDeps(head: Record<string, string>, working: Record<string, string>, changed: string[]): EolGuardDeps {
  return {
    readWorking: async (p) => (p in working ? enc(working[p]) : undefined),
    readHead: async (p) => (p in head ? enc(head[p]) : undefined),
    readCommitted: async () => undefined,
    changedFiles: async () => changed.map((path) => ({ path, was: path })),
    newCommits: async () => [],
    gitShowsEndingChange: async () => true,
  };
}

describe("eol guard", () => {
  test("a write that converted a tracked LF file to CRLF gets a note naming the file and both counts", async () => {
    const guard = createEolGuard(fakeDeps({ "a.md": LF3, "b.md": LF3 }, { "a.md": CRLF3, "b.md": CRLF3 }, ["a.md", "b.md"]));
    guard.runStarted();
    const note = await guard.toolFinished("write", { path: "a.md" }, false);
    expect(note).toContain("a.md");
    expect(note).toContain("LF-only (3 lines) at HEAD");
    expect(note).toContain("CRLF-only (3 lines)");
    expect(note).not.toContain("b.md"); // another file's conversion waits for a call that could have made it
  });

  test("an edit that kept the endings, or touched an untracked or outside file, stays quiet", async () => {
    const guard = createEolGuard(fakeDeps({ "a.md": LF3 }, { "a.md": LF3 + "d\n", "new.md": CRLF3 }, ["a.md"]));
    guard.runStarted();
    expect(await guard.toolFinished("edit", { path: "a.md" }, false)).toBeUndefined();
    expect(await guard.toolFinished("write", { path: "new.md" }, false)).toBeUndefined();
    expect(await guard.toolFinished("write", { path: "/outside/x.md" }, false)).toBeUndefined();
  });

  test("after a shell command, every changed tracked file is checked and converted ones are listed", async () => {
    const guard = createEolGuard(
      fakeDeps({ "a.py": LF3, "b.py": CRLF3, "c.py": LF3 }, { "a.py": CRLF3, "b.py": LF3, "c.py": LF3 + "x\n" }, ["a.py", "b.py", "c.py"]),
    );
    guard.runStarted();
    const note = await guard.toolFinished("bash", { command: "python fix.py" }, false);
    expect(note).toContain("a.py was LF-only");
    expect(note).toContain("b.py was CRLF-only");
    expect(note).not.toContain("c.py");
    expect(await guard.toolFinished("powershell", { command: "git status" }, false)).toBeUndefined();
  });

  test("a converted file is reported once per run, and again in a new run", async () => {
    const guard = createEolGuard(fakeDeps({ "a.md": LF3 }, { "a.md": CRLF3 }, ["a.md"]));
    guard.runStarted();
    expect(await guard.toolFinished("write", { path: "a.md" }, false)).toBeDefined();
    expect(await guard.toolFinished("bash", { command: "ls" }, false)).toBeUndefined();
    guard.runStarted();
    expect(await guard.toolFinished("bash", { command: "ls" }, false)).toBeDefined();
  });

  test("above 200 changed files a shell command is not checked, and the guard says so once per run", async () => {
    const guardFor = (n: number) => {
      const files = Array.from({ length: n }, (_, i) => `f${i}.md`);
      const same = Object.fromEntries(files.map((f) => [f, LF3]));
      return createEolGuard(fakeDeps(same, same, files));
    };
    const atLimit = guardFor(200);
    atLimit.runStarted();
    expect(await atLimit.toolFinished("bash", { command: "ls" }, false)).toBeUndefined();

    const over = guardFor(201);
    over.runStarted();
    const note = await over.toolFinished("bash", { command: "ls" }, false);
    expect(note).toContain("201 tracked files differ from HEAD");
    expect(note).toContain("not checked");
    expect(await over.toolFinished("bash", { command: "ls" }, false)).toBeUndefined();
    over.runStarted();
    expect(await over.toolFinished("bash", { command: "ls" }, false)).toContain("not checked");
  });

  test("above 200 files in a new commit, it is not checked, and the guard says so once per run", async () => {
    const changes = Array.from({ length: 201 }, (_, i) => ({ path: `f${i}.md`, was: `f${i}.md` }));
    const guard = createEolGuard({ ...fakeDeps({}, {}, []), newCommits: async () => [{ from: "a", to: "b", changes }] });
    guard.runStarted();
    expect(await guard.toolFinished("bash", { command: "x" }, false)).toContain("201 files changed in a new commit");
    expect(await guard.toolFinished("bash", { command: "x" }, false)).toBeUndefined();
  });

  test("a failed write and a non-file, non-shell tool are ignored", async () => {
    const guard = createEolGuard(fakeDeps({ "a.md": LF3 }, { "a.md": CRLF3 }, ["a.md"]));
    guard.runStarted();
    expect(await guard.toolFinished("write", { path: "a.md" }, true)).toBeUndefined();
    expect(await guard.toolFinished("read", { path: "a.md" }, false)).toBeUndefined();
  });
});

describe("parseNameStatus", () => {
  test("names come back as they are, and a rename keeps its old name", () => {
    expect(parseNameStatus('M\0q"uo\nte.txt\0R080\0old.txt\0dir/new.txt\0D\0gone.txt\0')).toEqual([
      { path: 'q"uo\nte.txt', was: 'q"uo\nte.txt' },
      { path: "dir/new.txt", was: "old.txt" },
      { path: "gone.txt", was: "gone.txt" },
    ]);
    expect(parseNameStatus("")).toEqual([]);
  });
});
