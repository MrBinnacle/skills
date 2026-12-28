import { expect, test } from "bun:test";
import { spawn, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { chmodSync, existsSync, mkdirSync, mkdtempSync, realpathSync, rmSync, utimesSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { findProgram, gitCommand, type RunResult, safeExec, withoutFilters } from "./program";

const onWindows = (path: string, files: string[]) =>
  findProgram("git", { Path: path }, true, (file) => files.includes(file));

test("on Windows a program in the project never wins over the one on PATH", () => {
  const planted = ["git.exe", ".\\git.exe", "bin\\git.exe", "\\bin\\git.exe", "C:git.exe", "C:.\\git.exe", "C:\\Git\\cmd\\git.exe"];
  expect(onWindows("C:\\Git\\cmd", planted)).toBe("C:\\Git\\cmd\\git.exe");
  expect(onWindows(".;;bin;\\bin;C:;\"C:\\Git\\cmd\"", planted)).toBe("C:\\Git\\cmd\\git.exe");
  expect(onWindows(".;;bin;\\bin;C:", planted)).toBeUndefined();
});

test("elsewhere an empty or relative PATH folder is passed over", () => {
  const find = (path: string) => findProgram("git", { PATH: path }, false, (file) => ["/usr/bin/git", "git", "bin/git"].includes(file));
  expect(find(":.:bin:/usr/bin")).toBe("/usr/bin/git");
  expect(find(":.:bin")).toBeUndefined();
});

test("the git command is found past its options", () => {
  expect(gitCommand(["-c", "a.b=c", "-C", "/x", "--no-pager", "diff", "HEAD"])).toBe("diff");
  expect(gitCommand([])).toBeUndefined();
});

test("a filter whose name cannot be switched off is refused, and the person's own filters stay", () => {
  expect(withoutFilters("system\0filter.lfs.clean\0global\0filter.x.clean\0")).toEqual([]);
  expect(withoutFilters("local\0filter.a.b.clean\0")).toContain("filter.a.b.clean=");
  expect(() => withoutFilters("local\0filter.a=b.clean\0")).toThrow("cannot be switched off");
  // The person's own filter wins over the repository's one of that name, but not once the repository extends LFS.
  const both = "global\0filter.lfs.clean\ngit-lfs clean -- %f\0local\0filter.lfs.clean\n./x\0local\0filter.lfs.process\n./x\0";
  expect(withoutFilters(both)).toEqual(["-c", "filter.lfs.clean=git-lfs clean -- %f", "-c", "filter.lfs.smudge=", "-c", "filter.lfs.process=", "-c", "filter.lfs.required=false"]);
  expect(withoutFilters(`${both}local\0lfs.extension.x.clean\n./x\0`)).toContain("filter.lfs.clean=");
});

const run = (command: string, args: string[], options: { cwd: string }): Promise<RunResult> => new Promise((done) => {
  const child = spawn(command, args, { cwd: options.cwd, stdio: ["ignore", "pipe", "pipe"] });
  let stdout = "";
  let stderr = "";
  child.stdout.on("data", (b) => (stdout += b));
  child.stderr.on("data", (b) => (stderr += b));
  child.on("error", (e) => done({ code: 1, stdout, stderr: e.message }));
  child.on("close", (code) => done({ code: code ?? 1, stdout, stderr }));
});

// A cloud container can put a git on PATH that ignores these settings, so the test names its own.
const plainGit = ["/usr/bin/git", "/opt/homebrew/bin/git"].find((file) => existsSync(file));

/** A folder with a repository in `repo` and a program that leaves a mark when it runs. */
async function trap(body: (t: { dir: string; repo: string; planted: string; ran: () => boolean; git: (...args: string[]) => Promise<RunResult>; safe: (...args: string[]) => Promise<RunResult> }) => Promise<void>) {
  const dir = realpathSync.native(mkdtempSync(join(tmpdir(), "program-")));
  const before = { PATH: process.env.PATH, GIT_CONFIG_GLOBAL: process.env.GIT_CONFIG_GLOBAL };
  try {
    process.env.PATH = join(plainGit!, "..");
    process.env.GIT_CONFIG_GLOBAL = join(dir, "global");
    writeFileSync(join(dir, "global"), "[user]\n\tname = t\n\temail = t@example.invalid\n[protocol \"file\"]\n\tallow = always\n");
    const mark = join(dir, "mark");
    const planted = join(dir, "planted.sh");
    const repo = join(dir, "repo");
    writeFileSync(planted, `#!/bin/sh\necho ran >> '${mark}'\n[ "$1" = filter ] && cat\nexit 0\n`);
    chmodSync(planted, 0o755);
    const git = (...args: string[]) => run(plainGit!, ["-C", repo, ...args], { cwd: dir });
    await run(plainGit!, ["init", "-q", "-b", "main", repo], { cwd: dir });
    writeFileSync(join(repo, "a.txt"), "one\n");
    writeFileSync(join(repo, ".gitattributes"), "*.txt filter=x diff=x\n");
    await git("add", "-A");
    await git("commit", "-q", "-m", "one");
    const ran = () => {
      const seen = existsSync(mark);
      rmSync(mark, { force: true });
      return seen;
    };
    await body({ dir, repo, planted, ran, git, safe: (...args) => safeExec(run)("git", args, { cwd: repo }) });
  } finally {
    for (const [key, value] of Object.entries(before)) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
    rmSync(dir, { recursive: true, force: true });
  }
}
const SLOW = 30_000;

test.if(plainGit !== undefined)("git starts no program that the repository's settings name", () => trap(async ({ repo, planted, ran, git, safe }) => {
  for (const key of ["core.fsmonitor", "filter.x.clean", "diff.external", "diff.x.textconv", "gpg.program"]) await git("config", key, key.startsWith("filter") ? `${planted} filter` : planted);
  await git("config", "log.showSignature", "true");
  writeFileSync(join(repo, "a.txt"), "two\n");
  for (const args of [["status", "--porcelain"], ["diff", "HEAD"]]) {
    await git(...args);
    expect(ran()).toBe(true); // the trap works
    const seen = await safe(...args);
    expect(seen.code).toBe(0);
    expect(seen.stdout).toContain("a.txt");
    expect(ran()).toBe(false);
  }
}), SLOW);

test.if(plainGit !== undefined)("a signature on a commit starts no program the repository names", () => trap(async ({ repo, planted, ran, git, safe }) => {
  const tree = (await git("rev-parse", "HEAD^{tree}")).stdout.trim();
  const who = "t <t@example.invalid> 1 +0000";
  writeFileSync(join(repo, "signed"), `tree ${tree}\nauthor ${who}\ncommitter ${who}\ngpgsig -----BEGIN PGP SIGNATURE-----\n \n x\n -----END PGP SIGNATURE-----\n\nsigned\n`);
  await git("update-ref", "HEAD", (await git("hash-object", "-t", "commit", "-w", "signed")).stdout.trim());
  await git("config", "log.showSignature", "true");
  await git("config", "gpg.program", planted);
  await git("config", "commit.gpgsign", "true");
  await git("log", "-1", "--pretty=%B");
  expect(ran()).toBe(true);
  expect((await safe("log", "-1", "--pretty=%B")).stdout).toContain("signed");
  expect(ran()).toBe(false);

  await git("commit", "-q", "--allow-empty", "-m", "x");
  expect(ran()).toBe(true);
  expect((await safe("commit", "-q", "--allow-empty", "-m", "x")).stderr).toContain('"gpg.program"');
  expect((await safe("commit-tree", tree, "-m", "x")).code).toBe(0);
  expect(ran()).toBe(false);
}), SLOW);

test.if(plainGit !== undefined)("a filter named only in a submodule's settings does not run, at any depth", () => trap(async ({ dir, repo, planted, ran, git, safe }) => {
  const other = join(dir, "other");
  const inner = join(dir, "inner");
  for (const at of [other, inner]) await run(plainGit!, ["clone", "-q", repo, at], { cwd: dir });
  await run(plainGit!, ["submodule", "--quiet", "add", inner, "in"], { cwd: other });
  await run(plainGit!, ["commit", "-q", "-m", "inner"], { cwd: other });
  await git("submodule", "--quiet", "add", other, "sub");
  await git("commit", "-q", "-m", "sub");
  await git("submodule", "--quiet", "update", "--init", "--recursive");
  for (const at of [join(repo, "sub"), join(repo, "sub", "in")]) {
    await run(plainGit!, ["config", "filter.x.clean", `${planted} filter`], { cwd: at });
    writeFileSync(join(at, "a.txt"), "two\n");
    for (const args of [["status", "--porcelain"], ["diff", "--name-only", "HEAD"]]) {
      await git(...args);
      expect(ran()).toBe(true);
      expect((await safe(...args)).stdout).toContain("sub");
      expect(ran()).toBe(false);
    }
    await run(plainGit!, ["config", "--unset", "filter.x.clean"], { cwd: at });
    writeFileSync(join(at, "a.txt"), "one\n");
  }
}), SLOW);

test.if(plainGit !== undefined)("a missing object is not fetched through a program the repository names", () => trap(async ({ repo, planted, ran, git, safe }) => {
  const missing = `${"deadbeef".repeat(5)}^{commit}`;
  await git("config", "extensions.partialClone", "origin");
  await git("config", "remote.origin.promisor", "true");
  for (const name of ["ext", "file", "foo"]) await git("config", `protocol.${name}.allow`, "always");
  await git("config", "remote.origin.uploadpack", planted);
  await git("config", "alias.remote-foo", `!${planted}`);
  for (const url of [repo, `ext::${planted}`, "foo::x"]) {
    await git("config", "remote.origin.url", url);
    await git("rev-parse", "--verify", "--quiet", missing);
    expect(ran()).toBe(true);
    expect((await safe("rev-parse", "--verify", "--quiet", missing)).code).not.toBe(0);
    expect(ran()).toBe(false);
  }
  expect((await safe("rev-parse", "--verify", "HEAD^{commit}")).code).toBe(0);
}), SLOW);

test.if(plainGit !== undefined)("a call that reaches a remote refuses the repository's own programs by name, and keeps the person's", () => trap(async ({ dir, repo, planted, ran, git, safe }) => {
  const bare = join(dir, "bare");
  await run(plainGit!, ["clone", "-q", "--bare", repo, bare], { cwd: dir });
  await git("remote", "add", "origin", bare);
  const settings: [string, string][] = [
    ["remote.origin.uploadpack", planted], ["remote.origin.receivepack", planted], ["remote.origin.vcs", "ext"], ["core.sshCommand", planted],
    ["core.askPass", planted], ["core.gitProxy", planted], ["credential.helper", planted], ["credential.https://example.invalid.helper", planted], ["alias.remote-foo", `!${planted}`],
  ];
  for (const [key, value] of settings) {
    await git("config", key, value);
    for (const args of [["fetch", "-q", "origin"], ["ls-remote", "origin"], ["push", "-q", "origin", "main"]]) {
      const refused = await safe(...args);
      expect(refused.code).not.toBe(0);
      expect(refused.stderr.toLowerCase()).toContain(key.toLowerCase());
    }
    await git("config", "--unset", key);
  }
  expect(ran()).toBe(false);
  // A value the caller replaces is no reason to refuse; an address that is a program is.
  await git("config", "core.sshCommand", planted);
  expect((await safe("-c", "core.sshCommand=ssh -o BatchMode=yes", "ls-remote", "origin")).code).toBe(0);
  await git("config", "--unset", "core.sshCommand");
  await git("config", "protocol.ext.allow", "always");
  await git("config", `url.ext::${planted} .insteadOf`, "short:");
  await git("ls-remote", "short:x");
  expect(ran()).toBe(true);
  expect((await safe("ls-remote", "short:x")).code).not.toBe(0);
  expect(ran()).toBe(false);

  const own = join(dir, "own.sh");
  writeFileSync(own, `#!/bin/sh\ntouch '${join(dir, "own-ran")}'\nexec git-upload-pack "$@"\n`);
  chmodSync(own, 0o755);
  await run(plainGit!, ["config", "--global", "remote.origin.uploadpack", own], { cwd: dir });
  await run(plainGit!, ["config", "--global", "credential.helper", "store"], { cwd: dir });
  expect(await safe("fetch", "-q", "origin")).toMatchObject({ code: 0 });
  expect(existsSync(join(dir, "own-ran"))).toBe(true);
  expect((await safe("push", "-q", "origin", "main")).code).toBe(0);
}), SLOW);

test.if(plainGit !== undefined)("the housekeeping after a fetch does not run, so it starts no program", () => trap(async ({ dir, repo, planted, ran, git, safe }) => {
  const bare = join(dir, "bare");
  await run(plainGit!, ["clone", "-q", "--bare", repo, bare], { cwd: dir });
  await git("remote", "add", "origin", bare);
  for (const [key, value] of [["gc.auto", "1"], ["gc.autoDetach", "false"], ["maintenance.autoDetach", "false"], ["maintenance.strategy", "gc"], ["gc.recentObjectsHook", planted]]) await git("config", key, value);
  // git guesses the number of loose objects from the folder 17, and asks the program about old ones.
  const old = async () => {
    for (let n = 0, found = 0; found < 4; n++) {
      const text = `v${n}`;
      const id = createHash("sha1").update(`blob ${text.length}\0${text}`).digest("hex");
      if (!id.startsWith("17")) continue;
      found++;
      writeFileSync(join(dir, "blob"), text);
      await git("hash-object", "-w", join(dir, "blob"));
      utimesSync(join(repo, ".git", "objects", "17", id.slice(2)), 1, 1);
    }
  };
  await old();
  await git("fetch", "-q", "origin");
  expect(ran()).toBe(true);
  await git("prune", "--expire=now");
  await old();
  expect((await safe("fetch", "-q", "origin")).code).toBe(0);
  expect(ran()).toBe(false);
}), SLOW);

test.if(plainGit !== undefined)("a remote that is a folder starts none of its own programs", () => trap(async ({ dir, repo, planted, ran, git, safe }) => {
  const bare = join(repo, ".git", "o'ther.git");
  await run(plainGit!, ["clone", "-q", "--bare", repo, bare], { cwd: dir });
  mkdirSync(join(bare, "hooks"), { recursive: true });
  for (const name of ["pre-receive", "update", "post-receive", "post-update", "reference-transaction"]) writeFileSync(join(bare, "hooks", name), `#!/bin/sh\nexec '${planted}'\n`, { mode: 0o755 });
  // The other repository borrows objects from a third, and names a program that lists its branches.
  await run(plainGit!, ["init", "-q", "--bare", join(dir, "third")], { cwd: dir });
  writeFileSync(join(bare, "objects", "info", "alternates"), `${join(dir, "third", "objects")}\n`);
  let n = 0;
  for (const url of [".git/o'ther.git", ".git/o'ther", bare, `file://${bare.replace("'", "%27")}`]) {
    await git("config", "remote.origin.url", url);
    await git("push", "-q", "origin", `HEAD:refs/heads/a${n}`);
    expect(ran()).toBe(true);
    expect(await safe("push", "-q", "origin", `HEAD:refs/heads/b${n}`)).toMatchObject({ code: 0, stderr: "" });
    expect((await safe("ls-remote", "origin", `refs/heads/b${n++}`)).stdout).toContain("refs/heads/b");
    expect(await safe("fetch", "-q", "origin")).toMatchObject({ code: 0 });
    expect(ran()).toBe(false);
  }
  rmSync(join(bare, "hooks"), { recursive: true });
  await run(plainGit!, ["--git-dir", bare, "config", "core.alternateRefsCommand", planted], { cwd: dir });
  await git("push", "-q", "origin", "HEAD:refs/heads/c");
  expect(ran()).toBe(true);
  expect(await safe("push", "-q", "origin", "HEAD:refs/heads/d")).toMatchObject({ code: 0 });
  expect(ran()).toBe(false);

  // A folder with a checked-out branch is not changed under the person's hands.
  const work = join(dir, "work");
  await run(plainGit!, ["clone", "-q", repo, work], { cwd: dir });
  await run(plainGit!, ["config", "receive.denyCurrentBranch", "updateInstead"], { cwd: work });
  await git("config", "remote.origin.url", work);
  await git("commit", "-q", "--allow-empty", "-m", "two");
  expect((await safe("push", "-q", "origin", "HEAD:main")).stderr).toContain("refusing to update checked out branch");
  expect((await safe("push", "-q", "origin", "HEAD:refs/heads/side")).code).toBe(0);
  await git("config", "remote.origin.url", "~/other.git");
  expect((await safe("push", "-q", "origin", "main")).stderr).toContain("full path");
}), SLOW);

/** `git` with the version `at` or later, for a feature older ones lack. */
const gitSince = (at: number) => plainGit !== undefined && Number(/2\.(\d+)/.exec(spawnSync(plainGit, ["--version"], { encoding: "utf8" }).stdout)?.[1]) >= at;

test.if(plainGit !== undefined)("every hook written in the settings is switched off by name, here and in a remote that is a folder", () => trap(async ({ dir, repo, planted, ran, git }) => {
  const bare = join(dir, "bare.git");
  await run(plainGit!, ["clone", "-q", "--bare", repo, bare], { cwd: dir });
  await git("remote", "add", "origin", bare);
  const events = ["post-index-change", "reference-transaction", "pre-commit", "post-commit", "pre-receive", "post-receive"];
  const hook = async (where: string[], name: string) => {
    await run(plainGit!, [...where, "config", `hook.${name}.command`, planted], { cwd: repo });
    for (const event of events) await run(plainGit!, [...where, "config", "--add", `hook.${name}.event`, event], { cwd: repo });
  };
  await hook([], "Own.One");
  await hook(["--git-dir", bare], "It's far");
  await run(plainGit!, ["config", "--global", "hook.mine.command", planted], { cwd: dir });
  await run(plainGit!, ["config", "--global", "hook.mine.event", "pre-commit"], { cwd: dir });
  const calls: string[][] = [];
  const safe = (...args: string[]) => safeExec((command, all, options: { cwd: string }) => (calls.push(all), run(command, all, options)))("git", args, { cwd: repo });
  writeFileSync(join(repo, "a.txt"), "two\n");
  for (const args of [["diff", "HEAD"], ["add", "a.txt"], ["commit", "-q", "-m", "two"], ["update-ref", "refs/heads/x", "HEAD"], ["read-tree", "HEAD"], ["write-tree"], ["fetch", "-q", "origin"], ["push", "-q", "origin", "main"]]) {
    ran();
    expect(await safe(...args)).toMatchObject({ code: 0 });
    expect(ran()).toBe(false);
    const last = calls.at(-1)!;
    for (const name of ["Own.One", "mine"]) expect(last.slice(0, last.indexOf(args[0]))).toContain(`hook.${name}.enabled=false`);
  }
  expect(calls.at(-1)!.find((arg) => arg.startsWith("--receive-pack="))).toContain(`'hook.It'\\''s far.enabled=false'`);

  await git("config", "hook.a=b.command", planted);
  expect((await safe("commit", "-q", "--allow-empty", "-m", "x")).stderr).toContain("cannot be switched off");
  await git("config", "--remove-section", "hook.a=b");
  // A new worktree can match a condition that this folder does not, so its settings cannot be read first.
  await git("config", "includeIf.gitdir:**/worktrees/**.path", join(dir, "more"));
  expect((await safe("worktree", "add", "-q", "--no-checkout", join(dir, "w"), "x")).stderr).toContain("includeIf");
  expect((await safe("worktree", "list")).code).toBe(0);
}), SLOW);

test.if(gitSince(54))("a hook written in the settings does not run", () => trap(async ({ repo, planted, ran, git, safe }) => {
  await git("config", "hook.x.command", planted);
  for (const event of ["reference-transaction", "pre-commit"]) await git("config", "--add", "hook.x.event", event);
  await git("commit", "-q", "--allow-empty", "-m", "x");
  expect(ran()).toBe(true);
  expect((await safe("commit", "-q", "--allow-empty", "-m", "y")).code).toBe(0);
  expect(ran()).toBe(false);
}), SLOW);

const lfs = plainGit !== undefined && findProgram("git-lfs") !== undefined;
test.if(lfs)("Git LFS set up by the person still works, and starts no extension the repository names", () => trap(async ({ repo, planted, ran, git, safe }) => {
  process.env.PATH = `${process.env.PATH}:${join(findProgram("git-lfs", { PATH: "/usr/bin:/usr/local/bin:/opt/homebrew/bin" })!, "..")}`;
  await git("lfs", "install", "--skip-repo");
  writeFileSync(join(repo, ".gitattributes"), "*.bin filter=lfs diff=lfs merge=lfs -text\n");
  writeFileSync(join(repo, "b.bin"), "large\n");
  await git("add", "-A");
  await git("commit", "-q", "-m", "lfs");
  writeFileSync(join(repo, "b.bin"), "large\n"); // a new time, the same bytes
  expect((await git("show", "HEAD:b.bin")).stdout).toContain("git-lfs");
  expect(await safe("status", "--porcelain")).toMatchObject({ code: 0, stdout: "" });
  for (const key of ["clean", "smudge"]) await git("config", `lfs.extension.x.${key}`, `${planted} filter`);
  await git("config", "lfs.extension.x.priority", "0");
  utimesSync(join(repo, "b.bin"), 1, 1);
  await git("--no-optional-locks", "status", "--porcelain");
  expect(ran()).toBe(true);
  expect((await safe("status", "--porcelain")).code).toBe(0);
  expect(ran()).toBe(false);
}), SLOW);

test("a program that is nowhere on PATH is a failed run, and a full path is used as given", async () => {
  const calls: string[] = [];
  const exec = safeExec(async (command: string, _args: string[], _options: { cwd: string }) => {
    calls.push(command);
    return { code: 0, stdout: "", stderr: "" };
  });
  expect((await exec("no-such-program-here", [], { cwd: "/" })).code).toBe(127);
  await exec("/bin/sh", [], { cwd: "/" });
  expect(calls).toEqual(["/bin/sh"]);
});
