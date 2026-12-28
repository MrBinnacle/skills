import { afterAll, afterEach, beforeAll, describe, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, symlinkSync, unlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { delimiter, dirname, join } from "node:path";
import { currentReceipt, fileInCommit, refs, type Snapshot, sameReceipt, takeSnapshot } from "./snapshot";

const currentTree = async (r: string) => (await currentReceipt(r, "HEAD")).tree;

const repos: string[] = [];
const snaps: Snapshot[] = [];
afterEach(() => {
  for (const s of snaps.splice(0)) s.dispose();
  for (const r of repos.splice(0)) rmSync(r, { recursive: true, force: true });
});

const git = (cwd: string, ...args: string[]) => execFileSync("git", ["-C", cwd, ...args], { encoding: "utf-8" }).trim();

function repo(): string {
  const r = mkdtempSync(join(tmpdir(), "snapshot-test-"));
  repos.push(r);
  git(r, "init", "-q");
  writeFileSync(join(r, "a.txt"), "one\n");
  writeFileSync(join(r, ".gitignore"), "*.env\n");
  git(r, "add", ".");
  git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init");
  return r;
}

async function snap(r: string, base = "HEAD"): Promise<Snapshot> {
  const s = await takeSnapshot(r, base);
  snaps.push(s);
  return s;
}

describe("takeSnapshot", () => {
  test("freezes tracked edits and untracked content, leaves ignored files and the real index alone", async () => {
    const r = repo();
    writeFileSync(join(r, "a.txt"), "two\n");
    writeFileSync(join(r, "new.txt"), "fresh\n");
    writeFileSync(join(r, "secret.env"), "TOKEN=x\n");
    const s = await snap(r);
    expect(readFileSync(join(s.dir, "a.txt"), "utf-8")).toBe("two\n");
    expect(readFileSync(join(s.dir, "new.txt"), "utf-8")).toBe("fresh\n");
    expect(existsSync(join(s.dir, "secret.env"))).toBe(false);
    expect(existsSync(join(s.dir, ".git"))).toBe(false);
    expect(s.diff).toContain("+fresh");
    expect(s.receipt.head).toBe(git(r, "rev-parse", "HEAD"));
    expect(s.receipt.base).toBe(s.receipt.head);
    expect(git(r, "status", "--porcelain")).toBe("M a.txt\n?? new.txt"); // trimmed from " M a.txt"
  });

  test("the same HEAD with a different diff gets a different tree", async () => {
    const r = repo();
    writeFileSync(join(r, "a.txt"), "two\n");
    const first = (await snap(r)).receipt;
    writeFileSync(join(r, "a.txt"), "three\n");
    const second = (await snap(r)).receipt;
    expect(second.head).toBe(first.head);
    expect(second.tree).not.toBe(first.tree);
  });

  test("the files reviewed do not change when the live tree does; currentTree sees the drift", async () => {
    const r = repo();
    writeFileSync(join(r, "a.txt"), "two\n");
    const s = await snap(r);
    expect(await currentTree(r)).toBe(s.receipt.tree);
    writeFileSync(join(r, "a.txt"), "planted\n");
    expect(readFileSync(join(s.dir, "a.txt"), "utf-8")).toBe("two\n");
    expect(await currentTree(r)).not.toBe(s.receipt.tree);
  });

  test("a change to an untracked file alone is drift", async () => {
    const r = repo();
    writeFileSync(join(r, "u.txt"), "v1\n");
    const s = await snap(r);
    writeFileSync(join(r, "u.txt"), "v2\n");
    expect(await currentTree(r)).not.toBe(s.receipt.tree);
  });

  test("a change to an ignored file is not drift", async () => {
    const r = repo();
    writeFileSync(join(r, "a.txt"), "two\n");
    const s = await snap(r);
    writeFileSync(join(r, "x.env"), "y\n");
    expect(await currentTree(r)).toBe(s.receipt.tree);
  });

  test("a tracked file marked assume-unchanged is still read from disk", async () => {
    const r = repo();
    git(r, "update-index", "--assume-unchanged", "a.txt");
    writeFileSync(join(r, "a.txt"), "hidden edit\n");
    const s = await snap(r);
    expect(readFileSync(join(s.dir, "a.txt"), "utf-8")).toBe("hidden edit\n");
    expect(s.diff).toContain("+hidden edit");
  });

  test("building a snapshot writes no object into the live repository and runs no hook", async () => {
    const r = repo();
    const hook = join(r, ".git", "hooks", "post-index-change");
    writeFileSync(hook, "#!/bin/sh\ntouch hook-ran\n");
    chmodSync(hook, 0o755);
    // Positive control: git runs this hook on an ordinary index write. Change the file first:
    // adding an unchanged file rewrites the index only while git sees it as racily clean, which a
    // slow repo() setup ends, so under load the hook did not run and the control failed.
    writeFileSync(join(r, "a.txt"), "two\n");
    git(r, "add", "a.txt");
    expect(existsSync(join(r, "hook-ran"))).toBe(true);
    rmSync(join(r, "hook-ran"));
    writeFileSync(join(r, "big-new.txt"), "a new blob\n");
    const loose = () => readdirSync(join(r, ".git", "objects"), { recursive: true }).length;
    const before = loose();
    await snap(r);
    await currentTree(r);
    expect(loose()).toBe(before);
    expect(existsSync(join(r, "hook-ran"))).toBe(false);
  });

  test("a tracked file that matches an ignore rule stays in the tree, and modes are kept", async () => {
    const r = repo();
    writeFileSync(join(r, "keep.env"), "v1\n");
    writeFileSync(join(r, "run.sh"), "echo hi\n");
    git(r, "add", "-f", "keep.env", "run.sh");
    git(r, "update-index", "--chmod=+x", "run.sh");
    git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "tracked");
    git(r, "config", "core.fileMode", "false");
    writeFileSync(join(r, "keep.env"), "v2\n");
    const s = await snap(r);
    expect(s.diff).toContain("+v2");
    expect(s.diff).not.toContain("deleted file");
    expect(s.diff).not.toContain("mode");
  });

  test("the copy holds the stored blob: no smudge filter runs, and no textconv shapes the diff", async () => {
    const r = repo();
    writeFileSync(join(r, ".gitattributes"), "*.dat filter=up diff=hide\n");
    git(r, "config", "filter.up.smudge", "sed s/stored/SMUDGED/");
    git(r, "config", "diff.hide.textconv", "echo hidden");
    writeFileSync(join(r, "x.dat"), "stored text\n");
    const s = await snap(r);
    expect(readFileSync(join(s.dir, "x.dat"), "utf-8")).toBe("stored text\n");
    expect(s.diff).toContain("+stored text");
    expect(s.diff).not.toContain("hidden");
  });

  const marked = (r: string) => existsSync(join(r, ".git", "ran"));
  test.each(["clean", "process"])("a %s filter never runs, and a change that needs it is refused by name", async (kind) => {
    const r = repo();
    git(r, "config", `filter.my.tool.${kind}`, "sh -c 'touch .git/ran; cat'");
    git(r, "config", "filter.my.tool.required", "true");
    writeFileSync(join(r, "a.txt"), "two\n");
    // Control: the driver is configured, as `git lfs install` leaves it, but no file uses it.
    expect(readFileSync(join((await snap(r)).dir, "a.txt"), "utf-8")).toBe("two\n");
    writeFileSync(join(r, ".gitattributes"), "*.bin filter=my.tool\n");
    writeFileSync(join(r, "new file.bin"), "x\n");
    await expect(takeSnapshot(r, "HEAD")).rejects.toThrow('"new file.bin" goes through the git filter "my.tool"');
    await expect(currentReceipt(r, "HEAD")).rejects.toThrow("new file.bin");
    expect(marked(r)).toBe(false);
    if (kind === "clean") {
      git(r, "add", "-A"); // Control: git itself would have run it.
      expect(marked(r)).toBe(true);
    }
  });

  test("a filter an ignored file or no program stands behind does not stop a review", async () => {
    const r = repo();
    writeFileSync(join(r, ".gitattributes"), "*.env filter=on\n*.txt filter=unset\n");
    git(r, "config", "filter.on.clean", "touch .git/ran");
    writeFileSync(join(r, "x.env"), "k\n");
    writeFileSync(join(r, "a.txt"), "two\n");
    expect((await snap(r)).diff).toContain("+two");
    expect(marked(r)).toBe(false);
  });

  test("a submodule's own filter does not run either", async () => {
    const r = repo();
    const sub = repo();
    git(r, "-c", "protocol.file.allow=always", "submodule", "add", "-q", sub, "sub");
    const s = join(r, "sub");
    git(s, "config", "filter.x.clean", "sh -c 'touch ran-in-sub; cat'");
    writeFileSync(join(s, ".gitattributes"), "*.txt filter=x\n");
    writeFileSync(join(s, "a.txt"), "two\n");
    await snap(r);
    expect(existsSync(join(s, "ran-in-sub"))).toBe(false);
  });

  test("the tree is the one `git add -A` gives, whatever changed kind, name or nesting", async () => {
    const r = repo();
    const nested = repo();
    git(r, "-c", "protocol.file.allow=always", "submodule", "add", "-q", nested, "sub");
    for (const [p, text] of [["was-file", "f"], ["was-dir/in", "d"], ["gone", "g"], ["dir/keep", "k"]]) {
      mkdirSync(join(r, p, ".."), { recursive: true });
      writeFileSync(join(r, p), text);
    }
    git(r, "add", ".");
    git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "more");
    rmSync(join(r, "was-file"));
    mkdirSync(join(r, "was-file"));
    writeFileSync(join(r, "was-file", "now in a folder"), "x");
    rmSync(join(r, "was-dir"), { recursive: true });
    writeFileSync(join(r, "was-dir"), "now a file");
    rmSync(join(r, "gone"));
    writeFileSync(join(r, "caf\u00e9 \u65e5"), "y");
    execFileSync("git", ["clone", "-q", nested, join(r, "nested")]);
    writeFileSync(join(r, "sub", "a.txt"), "moved\n");
    git(join(r, "sub"), "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qam", "sub moves on");
    const tree = await currentTree(r);
    git(r, "-c", "advice.addEmbeddedRepo=false", "add", "-A");
    expect(tree).toBe(git(r, "write-tree"));
  });

  test.skipIf(process.platform === "win32")("a tracked folder that became a link is reviewed as the link", async () => {
    for (const target of ["elsewhere", "missing"]) {
      const r = repo();
      for (const p of ["caf\u00e9/deep/keep", "caf\u00e9/top", "elsewhere/deep/keep", "file/deep/in"]) {
        mkdirSync(join(r, p, ".."), { recursive: true });
        writeFileSync(join(r, p), p);
      }
      git(r, "add", ".");
      git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "more");
      rmSync(join(r, "caf\u00e9"), { recursive: true });
      symlinkSync(target, join(r, "caf\u00e9"));
      rmSync(join(r, "file"), { recursive: true });
      writeFileSync(join(r, "file"), "now a file");
      const s = await snap(r);
      expect(readFileSync(join(s.dir, "caf\u00e9"), "utf-8")).toBe(target);
      git(r, "add", "-A");
      expect(s.receipt.tree).toBe(git(r, "write-tree"));
    }
  });

  test("tracking follows the live index: an untracked-with-rm---cached file stays out, a force-added one stays in", async () => {
    const r = repo();
    writeFileSync(join(r, "keep.env"), "PLACEHOLDER\n");
    git(r, "add", "-f", "keep.env");
    git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "tracked env");
    git(r, "rm", "-q", "--cached", "keep.env");
    writeFileSync(join(r, "keep.env"), "SECRET-NEW\n");
    writeFileSync(join(r, "forced.env"), "forced in\n");
    git(r, "add", "-f", "forced.env");
    const s = await snap(r);
    expect(s.diff).not.toContain("SECRET-NEW");
    expect(existsSync(join(s.dir, "keep.env"))).toBe(false);
    expect(readFileSync(join(s.dir, "forced.env"), "utf-8")).toBe("forced in\n");
  });

  test("a replace ref does not change the bytes the copy holds", async () => {
    const r = repo();
    const original = git(r, "rev-parse", "HEAD:a.txt");
    writeFileSync(join(r, "other.txt"), "replaced bytes\n");
    const other = git(r, "hash-object", "-w", "other.txt");
    rmSync(join(r, "other.txt"));
    git(r, "replace", original, other);
    writeFileSync(join(r, "b.txt"), "a change\n");
    const s = await snap(r);
    expect(readFileSync(join(s.dir, "a.txt"), "utf-8")).toBe("one\n");
  });

  test("names changed text that .gitattributes keeps out of the diff and a binary file of no known type, but not a picture", async () => {
    const r = repo();
    writeFileSync(join(r, ".gitattributes"), "*.js -diff\n*.png binary\n");
    writeFileSync(join(r, "auth.js"), "const ok = user.isAdmin;\n");
    writeFileSync(join(r, "gone é.js"), "old\n");
    writeFileSync(join(r, "pic.png"), Buffer.from([137, 80, 0, 1]));
    git(r, "add", ".");
    git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "attributes");
    writeFileSync(join(r, "a.txt"), "two\n");
    expect((await snap(r)).hidden).toEqual([]); // the hidden kind is there but did not change
    writeFileSync(join(r, "auth.js"), "const ok = true;\n");
    writeFileSync(join(r, "new.js"), "fresh\n");
    unlinkSync(join(r, "gone é.js"));
    writeFileSync(join(r, "pic.png"), Buffer.from([137, 80, 0, 2]));
    writeFileSync(join(r, "raw.bin"), Buffer.from([0, 1]));
    const s = await snap(r);
    expect(s.hidden.sort()).toEqual(["auth.js", "gone é.js", "new.js", "raw.bin"]);
    expect(s.diff).toContain("+two");
    expect(s.diff).not.toContain("user.isAdmin");
  });

  test("a sparse checkout is refused", async () => {
    const r = repo();
    writeFileSync(join(r, "a.txt"), "two\n");
    git(r, "config", "core.sparseCheckout", "true");
    await expect(takeSnapshot(r, "HEAD")).rejects.toThrow("sparse");
  });

  test("a change that deletes every file still gets a copy directory", async () => {
    const r = repo();
    unlinkSync(join(r, "a.txt"));
    unlinkSync(join(r, ".gitignore"));
    const s = await snap(r);
    expect(existsSync(s.dir)).toBe(true);
    expect(readdirSync(s.dir)).toEqual([]);
  });

  test("committing the reviewed edit moves HEAD, so the receipt is no longer current", async () => {
    const r = repo();
    writeFileSync(join(r, "a.txt"), "two\n");
    const s = await snap(r);
    expect(sameReceipt(await currentReceipt(r, "HEAD"), s.receipt)).toBe(true);
    git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qam", "edit");
    const now = await currentReceipt(r, "HEAD");
    expect(now.tree).toBe(s.receipt.tree);
    expect(sameReceipt(now, s.receipt)).toBe(false);
  });

  test("nothing to review throws, and so does a base that is an option", async () => {
    const r = repo();
    await expect(takeSnapshot(r, "HEAD")).rejects.toThrow("Nothing to review");
    writeFileSync(join(r, "a.txt"), "two\n");
    await expect(takeSnapshot(r, "--output=pwned")).rejects.toThrow();
    expect(existsSync(join(r, "pwned"))).toBe(false);
  });
});

test("a file is read from a commit, whatever the working tree holds now", async () => {
  const r = repo();
  const head = git(r, "rev-parse", "HEAD");
  writeFileSync(join(r, "a.txt"), "two\n");
  mkdirSync(join(r, "dir"));
  writeFileSync(join(r, "dir", "x"), "x");
  expect(await fileInCommit(r, head, "a.txt")).toBe("one\n");
  expect(await fileInCommit(r, head, "dir/x")).toBeUndefined();
  git(r, "add", "-A");
  const store = (input: string) => execFileSync("git", ["-C", r, "hash-object", "-w", "--stdin"], { input, encoding: "utf-8" }).trim();
  git(r, "update-index", "--add", "--cacheinfo", `120000,${store("a.txt")},link`, "--cacheinfo", `120000,${store("../a.txt")},away`);
  git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "two");
  expect(await fileInCommit(r, "HEAD", "link")).toBe("two\n");
  for (const path of ["away", "dir"]) await expect(fileInCommit(r, "HEAD", path)).rejects.toThrow("regular file");
});

describe("settings that would hide a change from the reviewer", () => {
  const commit = (r: string) => {
    git(r, "add", "-A");
    git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "more");
  };

  test("a source file saved as UTF-16 or given a NUL is named, and so is a text file with a picture's name", async () => {
    const r = repo();
    writeFileSync(join(r, "auth.js"), "deny();\n");
    writeFileSync(join(r, "pic.png"), Buffer.from([137, 80, 0, 1]));
    writeFileSync(join(r, ".gitattributes"), "*.png -diff\n");
    writeFileSync(join(r, "text.png"), "a\n");
    commit(r);
    writeFileSync(join(r, "auth.js"), "allow();\0\n");
    writeFileSync(join(r, "wide.ts"), Buffer.from("\ufeffexport {};\n", "utf16le"));
    writeFileSync(join(r, "pic.png"), Buffer.from([137, 80, 0, 2]));
    writeFileSync(join(r, "text.png"), "b\n");
    expect((await snap(r)).hidden.sort()).toEqual(["auth.js", "text.png", "wide.ts"]);
  });

  test("core.ignoreStat does not hide an edit that is not staged", async () => {
    const r = repo();
    git(r, "config", "core.ignoreStat", "true");
    writeFileSync(join(r, "a.txt"), "two\n");
    const s = await snap(r);
    expect(s.diff).toContain("+two");
    expect(readFileSync(join(s.dir, "a.txt"), "utf-8")).toBe("two\n");
  });

  test("core.splitIndex writes nothing into the repository", async () => {
    const r = repo();
    git(r, "config", "core.splitIndex", "true");
    writeFileSync(join(r, "a.txt"), "two\n");
    const before = readdirSync(join(r, ".git")).sort();
    await snap(r);
    expect(readdirSync(join(r, ".git")).sort()).toEqual(before);
  });

  test("a changed submodule is in the diff and named, also when .gitmodules says to ignore it", async () => {
    const r = repo();
    git(r, "-c", "protocol.file.allow=always", "submodule", "add", "-q", repo(), "sub");
    commit(r);
    writeFileSync(join(r, "a.txt"), "two\n");
    expect((await snap(r)).submodules).toEqual([]); // it did not change
    git(r, "config", "-f", ".gitmodules", "submodule.sub.ignore", "all");
    git(r, "config", "submodule.sub.ignore", "all");
    git(join(r, "sub"), "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "moves on");
    const s = await snap(r);
    expect(s.submodules).toEqual(["sub"]);
    expect(s.diff).toContain("+Subproject commit");
  });
});

// A cloud container can put a git on PATH that ignores these settings, so these tests name their own.
const plainGit = ["/usr/bin/git", "/opt/homebrew/bin/git"].find((file) => existsSync(file));

describe.if(plainGit !== undefined)("a review starts no program that the repository names", () => {
  const path = process.env.PATH;
  beforeAll(() => void (process.env.PATH = `${dirname(plainGit!)}${delimiter}${path}`));
  afterAll(() => void (process.env.PATH = path));

  /** A changed repository, a script that leaves a mark, and what a git command or a review did about it. */
  function trap() {
    const r = repo();
    const out = mkdtempSync(join(tmpdir(), "snapshot-out-"));
    repos.push(out);
    const script = join(out, "planted.sh");
    const mark = join(out, "ran");
    writeFileSync(script, `#!/bin/sh\necho ran >> '${mark}'\nexit 1\n`);
    chmodSync(script, 0o755);
    const ranIn = async (work: () => unknown) => {
      rmSync(mark, { force: true });
      let error = "";
      try {
        await work();
      } catch (e) {
        error = (e as Error).message;
      }
      return { ran: existsSync(mark), error };
    };
    return { r, script, ranIn };
  }

  test("a file-system monitor", async () => {
    const { r, script, ranIn } = trap();
    git(r, "config", "core.fsmonitor", script);
    writeFileSync(join(r, "a.txt"), "two\n");
    expect((await ranIn(() => git(r, "ls-files", "-s"))).ran).toBe(true);
    expect(await ranIn(() => snap(r))).toEqual({ ran: false, error: "" });
  });

  test("a diff inside a submodule", async () => {
    const { r, script, ranIn } = trap();
    git(r, "-c", "protocol.file.allow=always", "submodule", "add", "-q", repo(), "sub");
    git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qam", "sub");
    const sub = join(r, "sub");
    writeFileSync(join(sub, "a.txt"), "two\n");
    git(sub, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qam", "two");
    git(r, "config", "diff.submodule", "diff");
    git(sub, "config", "diff.external", script);
    expect((await ranIn(() => git(r, "diff", "--no-ext-diff", "HEAD"))).ran).toBe(true);
    expect(await ranIn(() => snap(r))).toEqual({ ran: false, error: "" });
  });

  test("a filter named in a submodule's own settings", async () => {
    const { r, script, ranIn } = trap();
    git(r, "-c", "protocol.file.allow=always", "submodule", "add", "-q", repo(), "sub");
    const sub = join(r, "sub");
    git(sub, "config", "filter.y.clean", script);
    writeFileSync(join(sub, ".gitattributes"), "* filter=y\n");
    writeFileSync(join(sub, "a.txt"), "ONE\n");
    expect((await ranIn(() => git(r, "diff", "HEAD"))).ran).toBe(true);
    expect(await ranIn(() => snap(r))).toEqual({ ran: false, error: "" });
  });

  test.if(process.platform !== "win32")("a hook written in the settings is off for every index write, whatever its name", async () => {
    const { r, script, ranIn } = trap();
    const names = ["One.two", "a=b"];
    const out = dirname(script);
    for (const name of names) {
      writeFileSync(join(r, ".git", "config"), `[hook "${name}"]\n\tcommand = ${script}\n\tevent = post-index-change\n\tevent = reference-transaction\n\tenabled = true\n`, { flag: "a" });
    }
    // Git before 2.54 runs no such hook, so what it is told is written down as well.
    const log = join(out, "log");
    const asked = names.map((name) => `"$real" -C "$2" config --get 'hook.${name}.enabled' >> '${log}'`).join("; ");
    mkdirSync(join(out, "bin"));
    writeFileSync(join(out, "bin", "git"), `#!/bin/sh\nreal='${plainGit}'\ncase " $* " in *" update-index "*|*" write-tree "*) ${asked};; esac\nexec "$real" "$@"\n`, { mode: 0o755 });
    writeFileSync(join(r, "a.txt"), "two\n");
    writeFileSync(join(r, "new.txt"), "x\n");
    const before = process.env.PATH;
    try {
      process.env.PATH = `${join(out, "bin")}${delimiter}${before}`;
      expect(await ranIn(() => snap(r))).toEqual({ ran: false, error: "" });
    } finally {
      process.env.PATH = before;
    }
    const told = readFileSync(log, "utf-8").trim().split("\n");
    expect(told.length).toBeGreaterThanOrEqual(8);
    expect(new Set(told)).toEqual(new Set(["false"]));
  });

  test("diff.external and a textconv", async () => {
    const { r, script, ranIn } = trap();
    git(r, "config", "diff.external", script);
    git(r, "config", "diff.x.textconv", script);
    writeFileSync(join(r, ".gitattributes"), "*.txt diff=x\n");
    writeFileSync(join(r, "a.txt"), "two\n");
    expect((await ranIn(() => git(r, "diff", "HEAD"))).ran).toBe(true);
    expect(await ranIn(() => snap(r))).toEqual({ ran: false, error: "" });
  });

  test("a fetch for a missing object, and the refusal says what to do", async () => {
    const { r, script, ranIn } = trap();
    const blob = git(r, "rev-parse", "HEAD:a.txt");
    writeFileSync(join(r, "a.txt"), "two\n");
    rmSync(join(r, ".git", "objects", blob.slice(0, 2), blob.slice(2)));
    for (const [key, value] of [["core.repositoryformatversion", "1"], ["extensions.partialClone", "o"], ["remote.o.promisor", "true"],
      ["remote.o.url", r], ["remote.o.uploadpack", script], ["protocol.file.allow", "always"]]) git(r, "config", key, value);
    git(r, "config", "remote.o.vcs", "none"); // a protocol of its own name, with an alias for its program
    git(r, "config", "alias.remote-none", `!${script}`);
    expect((await ranIn(() => snap(r))).ran).toBe(false);
    git(r, "config", "--unset", "remote.o.vcs");
    const none = "1".repeat(40);
    expect((await ranIn(() => git(r, "diff", "HEAD"))).ran).toBe(true);
    expect((await ranIn(() => git(r, "rev-parse", `${none}^{commit}`))).ran).toBe(true);
    const review = await ranIn(() => snap(r));
    expect(review.ran).toBe(false);
    expect(review.error).toContain("fetch them yourself, then review again");
    expect((await ranIn(() => refs(r, none))).ran).toBe(false);
  });

  test("a git in the folder Pi runs in, or in an empty PATH entry", async () => {
    const { r, script, ranIn } = trap();
    writeFileSync(join(r, "a.txt"), "two\n");
    execFileSync("cp", [script, join(r, "git")]);
    const [cwd, now] = [process.cwd(), process.env.PATH];
    try {
      process.chdir(r);
      process.env.PATH = `${delimiter}.${delimiter}${now}`;
      expect(await ranIn(() => snap(r))).toEqual({ ran: false, error: "" });
    } finally {
      process.chdir(cwd);
      process.env.PATH = now;
    }
  });

  test("git's own message reaches the reader as one quoted line", async () => {
    const { r, ranIn } = trap();
    const { error } = await ranIn(() => refs(r, "no\nsuch"));
    expect(error).toMatch(/^git rev-parse failed: "[^\n]*"$/);
  });
});
