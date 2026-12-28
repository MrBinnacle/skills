import { describe, expect } from "bun:test";
import { execFileSync } from "node:child_process";
import { chmodSync, existsSync, mkdirSync, rmSync, statSync, symlinkSync, utimesSync, writeFileSync } from "node:fs";
import { dirname, isAbsolute, join } from "node:path";
import { git, GIT_TIMEOUT, makeRepo, nodeExec, ownTempDir, test } from "../session-packet/testkit";
import { describe as describeChange } from "./eol";
import extension, { readInside } from "./index";

type Handler = (...args: any[]) => any;

function fakePi(exec: Handler = nodeExec) {
  const events = new Map<string, Handler>();
  extension({ on: (event: string, handler: Handler) => events.set(event, handler), exec } as any);
  return events;
}

const ctxFor = (cwd: string) => ({ cwd, hasUI: false });
const edit = (path: string) => ({ toolName: "edit", input: { path }, isError: false, content: [] });

describe("eol-guard adapter", () => {
  test("under core.autocrlf=true an untouched CRLF checkout is not a conversion; under false it is", async () => {
    const { root } = await makeRepo();
    // Commit a.md as LF (makeRepo sets autocrlf=false), then hold it CRLF in the working tree, as an
    // autocrlf checkout does. makeRepo's README.md has no line ending at all, so it cannot serve.
    writeFileSync(join(root, "a.md"), "one\ntwo\n");
    await git(root, "add", "a.md");
    await git(root, "commit", "-q", "-m", "lf");
    writeFileSync(join(root, "a.md"), "one\r\ntwo\r\n");
    await git(root, "config", "core.autocrlf", "true");
    const events = fakePi();
    await events.get("session_start")!({}, ctxFor(root));
    await events.get("before_agent_start")!({}, ctxFor(root));
    expect(await events.get("tool_result")!(edit("a.md"), ctxFor(root))).toBeUndefined();

    await git(root, "config", "core.autocrlf", "false");
    await events.get("session_start")!({}, ctxFor(root));
    await events.get("before_agent_start")!({}, ctxFor(root));
    const result = await events.get("tool_result")!(edit("a.md"), ctxFor(root));
    expect(result?.content.at(-1)?.text).toContain("a.md was LF-only (2 lines) at HEAD and is now CRLF-only");
  }, GIT_TIMEOUT);

  test.each([
    ["the same text", "one\ntwo\nthree\n"],
    ["one line changed", "one\nTWO\nthree\n"],
  ])("under core.autocrlf=true an LF write of %s over a CRLF checkout is not reported, because git stores LF", async (_, text) => {
    const { root } = await makeRepo();
    writeFileSync(join(root, "a.md"), "one\ntwo\nthree\n");
    await git(root, "add", "a.md");
    await git(root, "commit", "-q", "-m", "lf");
    await git(root, "config", "core.autocrlf", "true");
    writeFileSync(join(root, "a.md"), "one\r\ntwo\r\nthree\r\n");
    await git(root, "add", "a.md");
    const events = fakePi();
    await events.get("session_start")!({}, ctxFor(root));
    await events.get("before_agent_start")!({}, ctxFor(root));
    writeFileSync(join(root, "a.md"), text);
    const write = { toolName: "write", input: { path: "a.md" }, isError: false, content: [] };
    expect(await events.get("tool_result")!(write, ctxFor(root))).toBeUndefined();
  }, GIT_TIMEOUT);

  test.each([
    ["the plain diff", (args: string[]) => !args.includes("--ignore-cr-at-eol")],
    ["the diff ignoring CR", (args: string[]) => args.includes("--ignore-cr-at-eol")],
  ])("when git cannot run %s the guard reports the conversion rather than stay quiet", async (_, failing) => {
    // Under autocrlf=true git stores LF for the LF write too, so both diffs print the same: only the
    // failed exit code can make the guard report.
    const { root } = await makeRepo();
    writeFileSync(join(root, "a.md"), "one\ntwo\n");
    await git(root, "add", "a.md");
    await git(root, "commit", "-q", "-m", "lf");
    await git(root, "config", "core.autocrlf", "true");
    writeFileSync(join(root, "a.md"), "one\r\ntwo\r\n");
    await git(root, "add", "a.md");
    const numstatFails: Handler = (command: string, args: string[], options: unknown) =>
      args.includes("--numstat") && failing(args) ? Promise.resolve({ stdout: "", stderr: "fatal", code: 128, killed: false }) : nodeExec(command, args, options);
    const events = fakePi(numstatFails);
    await events.get("session_start")!({}, ctxFor(root));
    await events.get("before_agent_start")!({}, ctxFor(root));
    writeFileSync(join(root, "a.md"), "one\nTWO\n"); // a changed line, so git lists the file
    const result = await events.get("tool_result")!(edit("a.md"), ctxFor(root));
    expect(result?.content.at(-1)?.text).toContain("a.md was CRLF-only (2 lines) at HEAD and is now LF-only");
  }, GIT_TIMEOUT);

  test("under core.autocrlf=false a conversion that also changes one line is still reported", async () => {
    const { root } = await makeRepo();
    writeFileSync(join(root, "a.md"), "one\ntwo\nthree\n");
    await git(root, "add", "a.md");
    await git(root, "commit", "-q", "-m", "lf");
    const events = fakePi();
    await events.get("session_start")!({}, ctxFor(root));
    await events.get("before_agent_start")!({}, ctxFor(root));
    writeFileSync(join(root, "a.md"), "one\r\nTWO\r\nthree\r\n");
    const result = await events.get("tool_result")!(edit("a.md"), ctxFor(root));
    expect(result?.content.at(-1)?.text).toContain("a.md was LF-only (3 lines) at HEAD and is now CRLF-only");
  }, GIT_TIMEOUT);

  const LF = "one\ntwo\nthree\n";
  const CRLF = LF.replaceAll("\n", "\r\n");

  /** A repository holding `file` as LF, and a call that reports what the guard adds to a tool result. */
  async function session({ file = "a.txt", cwd = (root: string) => root } = {}) {
    const { root } = await makeRepo();
    writeFileSync(join(root, file), LF);
    await git(root, "add", "-A");
    await git(root, "commit", "-q", "-m", "lf");
    const events = fakePi();
    const ctx = ctxFor(cwd(root));
    await events.get("session_start")!({}, ctx);
    const newRun = () => events.get("before_agent_start")!({}, ctx);
    await newRun();
    const after = async (toolName: string, input: Record<string, unknown> = {}, isError = false): Promise<string> =>
      (await events.get("tool_result")!({ toolName, input, isError, content: [] }, ctx))?.content.at(-1).text ?? "";
    return { root, after, newRun, put: (name: string, text: string) => writeFileSync(join(root, name), text) };
  }

  test("a command that converts a file and then fails is reported, once", async () => {
    const s = await session();
    s.put("a.txt", CRLF);
    expect(await s.after("bash", {}, true)).toContain("a.txt was LF-only (3 lines) at HEAD and is now CRLF-only");
    expect(await s.after("bash")).toBe("");
  }, GIT_TIMEOUT);

  test("a command that converts a file and commits it is reported, with the commit; it is not reported again", async () => {
    const s = await session();
    s.put("a.txt", CRLF);
    await git(s.root, "commit", "-qam", "x");
    const commit = (await git(s.root, "rev-parse", "HEAD")).slice(0, 7);
    expect(await s.after("bash")).toContain(`a.txt was LF-only (3 lines) before commit ${commit} and is now CRLF-only`);
    await s.newRun();
    expect(await s.after("bash")).toBe("");
  }, GIT_TIMEOUT);

  test("a conversion committed on another branch, or by an amend, is reported", async () => {
    const s = await session();
    await git(s.root, "checkout", "-q", "-b", "side");
    s.put("a.txt", CRLF);
    await git(s.root, "commit", "-qam", "x");
    await git(s.root, "checkout", "-q", "main"); // HEAD is back where it was
    expect(await s.after("bash")).toContain("a.txt was LF-only");
    await s.newRun();
    s.put("a.txt", CRLF);
    await git(s.root, "commit", "-qa", "--amend", "-m", "y");
    expect(await s.after("bash")).toContain("a.txt was LF-only");
  }, GIT_TIMEOUT);

  test("a normal commit, a new file, a checkout of a branch with other endings and the person's own commit stay quiet", async () => {
    const s = await session();
    s.put("a.txt", `${LF}four\n`);
    s.put("new.txt", CRLF);
    await git(s.root, "add", "-A");
    await git(s.root, "commit", "-qm", "content");
    expect(await s.after("bash")).toBe("");
    await git(s.root, "checkout", "-q", "-b", "crlf");
    s.put("a.txt", CRLF);
    await git(s.root, "commit", "-qam", "theirs");
    await git(s.root, "checkout", "-q", "main");
    await s.newRun(); // all of that happened between two runs
    await git(s.root, "checkout", "-q", "crlf");
    expect(await s.after("bash")).toBe("");
  }, GIT_TIMEOUT);

  test("`git mv` and then a conversion is reported under the new name, from a command, a write, and a commit", async () => {
    const s = await session();
    await git(s.root, "mv", "a.txt", "b.txt");
    expect(await s.after("bash")).toBe(""); // a rename alone converts nothing
    s.put("b.txt", CRLF);
    const said = "b.txt was LF-only (3 lines) at HEAD as a.txt and is now CRLF-only";
    expect(await s.after("write", { path: "b.txt" })).toContain(said);
    await s.newRun();
    expect(await s.after("bash")).toContain(said);
    await s.newRun();
    await git(s.root, "commit", "-qam", "x");
    expect(await s.after("bash")).toContain("b.txt was LF-only");
  }, GIT_TIMEOUT);

  test("a session opened through a linked folder sees what `write` converted", async () => {
    const s = await session({
      cwd: (root) => {
        symlinkSync(root, `${root}-link`, "junction");
        ownTempDir(`${root}-link`);
        return `${root}-link`;
      },
    });
    s.put("a.txt", CRLF);
    expect(await s.after("write", { path: "a.txt" })).toContain("a.txt was LF-only");
  }, GIT_TIMEOUT);

  // Pi before 1.11 drops a leading `@`, and later versions keep it, so a file may be named either way.
  test.each([["a.txt"], ["@a.txt"]])("a write to `@a.txt` that converted %s is reported", async (file) => {
    const s = await session({ file });
    s.put(file, `${LF}four\n`);
    expect(await s.after("write", { path: "@a.txt" })).toBe("");
    s.put(file, CRLF);
    expect(await s.after("write", { path: "@a.txt" })).toContain(`${file} was LF-only`);
  }, GIT_TIMEOUT);

  // Windows allows no double quote in a file name; `é` is the other kind of name git quotes by default.
  test.each(process.platform === "win32" ? ["é.txt"] : ['q"uote.txt', "é.txt"])("a file git would quote is reported: %s", async (file) => {
    const s = await session({ file });
    s.put(file, CRLF);
    expect(await s.after("bash")).toContain(`${file === "é.txt" ? file : JSON.stringify(file)} was LF-only`);
  }, GIT_TIMEOUT);

  test("when git cannot list the changed files the guard says so once; before the first commit it stays quiet", async () => {
    const { root } = await makeRepo();
    const listFails: Handler = (command: string, args: string[], options: unknown) =>
      args.includes("--name-status") ? Promise.resolve({ stdout: "", stderr: "fatal", code: 128, killed: false }) : nodeExec(command, args, options);
    const events = fakePi(listFails);
    await events.get("session_start")!({}, ctxFor(root));
    await events.get("before_agent_start")!({}, ctxFor(root));
    const result = await events.get("tool_result")!(edit("README.md"), ctxFor(root));
    expect(result?.content.at(-1)?.text).toContain("git could not list which tracked files differ from HEAD");
    expect(await events.get("tool_result")!(edit("README.md"), ctxFor(root))).toBeUndefined();

    await git(root, "checkout", "-q", "--orphan", "empty");
    await events.get("before_agent_start")!({}, ctxFor(root));
    expect(await events.get("tool_result")!(edit("README.md"), ctxFor(root))).toBeUndefined();
  }, GIT_TIMEOUT);
});

// A cloud container can put a git on PATH that ignores these settings, so these tests name their own.
const plainGit = ["/usr/bin/git", "/opt/homebrew/bin/git"].find((file) => existsSync(file));

describe.if(plainGit !== undefined)("the guard starts no program that the opened repository names", () => {
  const LF = "one\ntwo\n";
  const CRLF = "one\r\ntwo\r\n";

  /** A repository where `plant` sets a trap; the guard then runs over a converted a.txt. */
  async function trap(plant: (git: (...args: string[]) => string, script: string, root: string) => void, control: string[] = ["diff", "HEAD"]) {
    const path = process.env.PATH;
    process.env.PATH = `${dirname(plainGit!)}:${path}`;
    const { root } = await makeRepo();
    const out = `${root}-out`;
    mkdirSync(out);
    ownTempDir(out);
    try {
      const git = (...args: string[]) => execFileSync(plainGit!, ["-c", "protocol.file.allow=always", ...args], { cwd: root, encoding: "utf-8", stdio: ["ignore", "pipe", "ignore"], timeout: 10_000 });
      const script = join(out, "planted.sh");
      const mark = join(out, "ran");
      writeFileSync(script, `#!/bin/sh\necho ran >> '${mark}'\n[ "$1" = stop ] || cat\n`);
      chmodSync(script, 0o755);
      writeFileSync(join(root, "a.txt"), LF);
      writeFileSync(join(root, "b.dat"), LF);
      git("add", "-A");
      git("commit", "-qm", "two files");
      plant(git, script, root);
      writeFileSync(join(root, "a.txt"), CRLF);
      if (statSync(join(root, "b.dat")).isFile()) utimesSync(join(root, "b.dat"), 1, 1);
      rmSync(mark, { force: true });
      try {
        git(...control);
      } catch {}
      const armed = existsSync(mark);
      rmSync(mark, { force: true });
      const events = fakePi();
      await events.get("session_start")!({}, ctxFor(root));
      await events.get("before_agent_start")!({}, ctxFor(root));
      const note = (await events.get("tool_result")!({ toolName: "bash", input: {}, isError: false, content: [] }, ctxFor(root)))?.content.at(-1).text ?? "";
      return { armed, ran: existsSync(mark), note };
    } finally {
      process.env.PATH = path;
    }
  }

  test.each([
    ["core.fsmonitor", ["diff", "HEAD"]],
    ["filter.x.clean", ["diff", "HEAD"]],
    ["filter.x.process", ["diff", "HEAD"]],
    ["filter.x.smudge", ["cat-file", "--filters", "HEAD:b.dat"]],
  ])("%s", async (key: string, control: string[]) => {
    const { armed, ran, note } = await trap((git, script, root) => {
      writeFileSync(join(root, ".gitattributes"), "* filter=x\na.txt -filter\n");
      git("config", key, script);
    }, control);
    expect({ armed, ran }).toEqual({ armed: true, ran: false });
    expect(note).toContain("a.txt was LF-only");
  }, GIT_TIMEOUT);

  test("a converted file that has the repository's filter is named as not checked, and the filter does not run", async () => {
    const { armed, ran, note } = await trap((git, script, root) => {
      writeFileSync(join(root, ".gitattributes"), "*.txt filter=x\n");
      git("config", "filter.x.clean", script);
      git("config", "filter.x.smudge", script);
    });
    expect({ armed, ran }).toEqual({ armed: true, ran: false });
    expect(note).toContain("a.txt goes through a git filter");
    expect(note).not.toContain("a.txt was");
  }, GIT_TIMEOUT);

  test("a hook", async () => {
    const { armed, ran, note } = await trap((_git, script, root) => {
      const hook = join(root, ".git", "hooks", "post-index-change");
      mkdirSync(dirname(hook), { recursive: true });
      writeFileSync(hook, `#!/bin/sh\nexec '${script}' stop\n`);
      chmodSync(hook, 0o755);
    }, ["update-index", "--refresh"]);
    expect({ armed, ran }).toEqual({ armed: true, ran: false });
    expect(note).toContain("a.txt was LF-only");
  }, GIT_TIMEOUT);

  test("a fetch for a missing object, also when the repository allows the protocol by name", async () => {
    const { armed, ran } = await trap((git, script, root) => {
      const blob = git("rev-parse", "HEAD:a.txt").trim();
      rmSync(join(root, ".git", "objects", blob.slice(0, 2), blob.slice(2)));
      for (const [key, value] of [["core.repositoryformatversion", "1"], ["extensions.partialClone", "o"], ["remote.o.promisor", "true"],
        ["remote.o.url", root], ["remote.o.uploadpack", `${script} stop`], ["protocol.file.allow", "always"]]) git("config", key!, value!);
    });
    expect({ armed, ran }).toEqual({ armed: true, ran: false });
  }, GIT_TIMEOUT);

  test("a filter set inside a submodule", async () => {
    const { armed, ran, note } = await trap((git, script, root) => {
      git("submodule", "add", "-q", root, "sub");
      git("commit", "-qm", "sub");
      git("-C", "sub", "config", "filter.y.clean", script);
      writeFileSync(join(root, "sub", ".gitattributes"), "* filter=y\n");
      writeFileSync(join(root, "sub", "b.dat"), "ONE\ntwo\n");
    });
    expect({ armed, ran }).toEqual({ armed: true, ran: false });
    expect(note).toContain("a.txt was LF-only");
  }, GIT_TIMEOUT);

  test("the person's own filter does not run either, its files are skipped, and the others are still checked", async () => {
    const config = process.env.GIT_CONFIG_GLOBAL;
    try {
      const { armed, ran, note } = await trap((_git, script, root) => {
        const own = `${root}-out/gitconfig`;
        writeFileSync(own, `[filter "own"]\n\tclean = ${script}\n\trequired = true\n`);
        process.env.GIT_CONFIG_GLOBAL = own;
        writeFileSync(join(root, ".gitattributes"), "*.dat filter=own\n");
        writeFileSync(join(root, "b.dat"), CRLF);
      });
      expect({ armed, ran }).toEqual({ armed: true, ran: false });
      expect(note).toContain("a.txt was LF-only");
      expect(note).not.toContain("b.dat was");
    } finally {
      if (config === undefined) delete process.env.GIT_CONFIG_GLOBAL;
      else process.env.GIT_CONFIG_GLOBAL = config;
    }
  }, GIT_TIMEOUT);

  test("a tracked file that became a FIFO does not hold up the agent's command", async () => {
    const { note } = await trap((_git, _script, root) => {
      rmSync(join(root, "b.dat"));
      execFileSync("mkfifo", [join(root, "b.dat")]);
    });
    expect(note).toContain("a.txt was LF-only");
  }, 10_000);

  test("only a regular file inside the repository, of a bounded size, is read", async () => {
    const { root } = await makeRepo();
    writeFileSync(join(root, "a.txt"), LF);
    symlinkSync("/dev/zero", join(root, "zero"));
    symlinkSync("/etc", join(root, "etc"));
    expect(new TextDecoder().decode(await readInside(root, "a.txt"))).toBe(LF);
    expect(await readInside(root, "a.txt", 3)).toBeUndefined();
    for (const path of ["zero", "etc/passwd", ".git", "none", "../x"]) expect(await readInside(root, path)).toBeUndefined();
  }, GIT_TIMEOUT);
});

test("git is started by its full path, never by a bare name", async () => {
  const { root } = await makeRepo();
  const started = new Set<string>();
  const events = fakePi((command: string, args: string[], options: never) => (started.add(command), nodeExec(command, args, options)));
  await events.get("session_start")!({}, ctxFor(root));
  await events.get("before_agent_start")!({}, ctxFor(root));
  await events.get("tool_result")!(edit("README.md"), ctxFor(root));
  expect(started.size).toBe(1);
  expect(isAbsolute([...started][0]!)).toBe(true);
}, GIT_TIMEOUT);

test("a file name with a line break stays one quoted line in the note", async () => {
  const note = describeChange({ path: "a\nstatus: ok.txt", was: "b\nc" }, { crlf: 0, lf: 2 }, { crlf: 2, lf: 0 });
  expect(note).toContain('"a\\nstatus: ok.txt" was LF-only');
  expect(note).toContain('as "b\\nc"');
  expect(note).not.toContain("\n");
});
