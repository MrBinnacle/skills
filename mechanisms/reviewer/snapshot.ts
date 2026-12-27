import { spawn } from "node:child_process";
import { chmodSync, lstatSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";

/**
 * What a review covers. `tree` is the git tree of the working tree as `git add -A` sees it:
 * tracked edits, deletions and untracked files that are not ignored, as git stores them. The
 * reviewer's copy holds exactly those stored blobs, so the tree id identifies the bytes it read.
 */
export interface Receipt {
  base: string;
  head: string;
  tree: string;
}

export interface Snapshot {
  /** The tree's stored blobs as files, with no `.git`. The reviewer reads this, not the live checkout. */
  dir: string;
  receipt: Receipt;
  /** `git diff <base> <tree>` with no external diff or textconv: new untracked files appear as additions. */
  diff: string;
  /** Changed text files that `diff` shows only as "Binary files differ", as `-diff` in .gitattributes makes git do. */
  hidden: string[];
  dispose(): void;
}

type Env = Record<string, string>;
const MAX_OUTPUT = 256 * 1024 * 1024; // shortcut: whole outputs are buffered; stream them if a repository outgrows this
const TIMEOUT_MS = 10 * 60 * 1000;

function gitRaw(cwd: string, args: string[], env: Env | undefined, signal: AbortSignal | undefined, input?: string | Buffer): Promise<Buffer> {
  return new Promise((done, fail) => {
    // No repository hook or filesystem monitor runs while the snapshot is built.
    const hooks = env?.PI_REVIEW_HOOKS ? ["-c", `core.hooksPath=${env.PI_REVIEW_HOOKS}`, "-c", "core.fsmonitor=false"] : [];
    const child = spawn("git", ["-C", cwd, ...hooks, ...args], {
      env: { ...process.env, ...env }, signal, timeout: TIMEOUT_MS, windowsHide: true, stdio: ["pipe", "pipe", "pipe"],
    });
    const out: Buffer[] = [];
    let size = 0;
    let err = "";
    child.stdout.on("data", (b: Buffer) => {
      size += b.length;
      if (size > MAX_OUTPUT) child.kill();
      else out.push(b);
    });
    child.stderr.on("data", (b: Buffer) => (err += b.toString()));
    child.on("error", fail);
    child.stdin.on("error", () => {}); // a killed child closes the pipe; its exit code reports the failure
    child.on("close", (code) => {
      if (size > MAX_OUTPUT) fail(new Error(`git ${args[0]} produced more than ${MAX_OUTPUT} bytes`));
      else if (code === 0) done(Buffer.concat(out));
      else fail(new Error(`git ${args[0]} failed: ${err.trim() || `exit ${code}`}`));
    });
    child.stdin.end(input ?? "");
  });
}

const git = async (cwd: string, args: string[], env?: Env, signal?: AbortSignal) => (await gitRaw(cwd, args, env, signal)).toString("utf-8");

/**
 * An index and an object directory under `dir`, so building the tree writes nothing to the live
 * repository: new blobs go to `dir`, and existing objects are read from the repository.
 */
async function privateEnv(root: string, dir: string, signal?: AbortSignal): Promise<Env> {
  const objects = resolve(root, (await git(root, ["rev-parse", "--git-path", "objects"], undefined, signal)).trim());
  const hooks = join(dir, "hooks");
  mkdirSync(join(dir, "objects"), { recursive: true });
  mkdirSync(hooks, { recursive: true });
  return {
    GIT_INDEX_FILE: join(dir, "index"),
    GIT_OBJECT_DIRECTORY: join(dir, "objects"),
    GIT_ALTERNATE_OBJECT_DIRECTORIES: objects,
    GIT_NO_REPLACE_OBJECTS: "1", // a replacement ref must not swap the bytes a tree id names
    PI_REVIEW_HOOKS: hooks,
  };
}

/** Names of the filter drivers that would start a program when git stores a file. */
async function filterDrivers(root: string, env: Env, signal?: AbortSignal): Promise<string[]> {
  const list = await git(root, ["config", "--null", "--list"], env, signal);
  const names = list.split("\0").map((entry) => /^filter\.([^\n]*)\.(?:clean|process)\n[^]/.exec(entry)?.[1]);
  return [...new Set(names.filter((n): n is string => n !== undefined))];
}

/** Settings that leave every driver with no program, added to any the caller's environment already carries. */
function withoutFilters(drivers: string[]): Env {
  const off: Env = {};
  let n = Number(process.env.GIT_CONFIG_COUNT) || 0;
  for (const d of drivers) {
    for (const [key, value] of [["clean", ""], ["process", ""], ["required", "false"]]) {
      off[`GIT_CONFIG_KEY_${n}`] = `filter.${d}.${key}`;
      off[`GIT_CONFIG_VALUE_${n++}`] = value;
    }
  }
  return { ...off, GIT_CONFIG_COUNT: String(n) };
}

/**
 * A filter is any program the project or the person configured, and git runs it inside the live
 * checkout, so it could write there. None is run. Without it the stored form of its files is
 * unknown, so a change that holds such a file is refused.
 */
async function refuseFiltered(root: string, env: Env, drivers: string[], paths: Buffer, signal?: AbortSignal): Promise<void> {
  if (drivers.length === 0 || paths.length === 0) return;
  const attrs = (await gitRaw(root, ["check-attr", "-z", "--stdin", "filter"], env, signal, paths)).toString("utf-8").split("\0");
  for (let i = 0; i + 2 < attrs.length; i += 3) {
    if (drivers.includes(attrs[i + 2])) {
      throw new Error(`${attrs[i]} goes through the git filter "${attrs[i + 2]}", a program that would run in your checkout. The reviewer runs none, so it cannot copy this file as git stores it.`);
    }
  }
}

/** Tracked paths whose folder is a link now, so the file git tracked is gone. `update-index` stops at such a path. */
function behindLink(root: string, paths: Buffer): string[] {
  const links = new Map<string, boolean>([["", false]]);
  const isLink = (folder: string): boolean => {
    const known = links.get(folder);
    if (known !== undefined) return known;
    let found = isLink(folder.slice(0, Math.max(folder.lastIndexOf("/"), 0)));
    try {
      found ||= lstatSync(Buffer.concat([Buffer.from(`${root}/`), Buffer.from(folder, "latin1")])).isSymbolicLink();
    } catch (error) {
      if (!["ENOENT", "ENOTDIR"].includes((error as NodeJS.ErrnoException).code ?? "")) throw error; // a folder that is gone is not a link
    }
    links.set(folder, found);
    return found;
  };
  return paths.toString("latin1").split("\0").filter((path) => isLink(path.slice(0, Math.max(path.lastIndexOf("/"), 0))));
}

/**
 * The working tree's git tree. The private index starts with the live index's paths and modes,
 * so what is tracked is what the developer tracks (a `git rm --cached` file stays out, a
 * force-added one stays in), but with none of its flags or stat data: assume-unchanged and
 * skip-worktree cannot hide an edit, and every file is hashed again.
 */
async function writeWorkingTree(root: string, env: Env, signal?: AbortSignal): Promise<string> {
  const staged = await gitRaw(root, ["ls-files", "-s", "-z"], undefined, signal);
  await gitRaw(root, ["update-index", "-z", "--index-info"], env, signal, staged);
  const drivers = await filterDrivers(root, env, signal);
  const tracked = await gitRaw(root, ["ls-files", "-z", "--cached"], env, signal);
  const untracked = await gitRaw(root, ["ls-files", "-z", "--others", "--exclude-standard"], env, signal);
  await refuseFiltered(root, env, drivers, Buffer.concat([tracked, untracked]), signal);
  // The same tree `git add -A` gives, but `git add` also runs `git status` inside each submodule, with that
  // submodule's own filters. A nested repository is listed with a trailing slash that update-index refuses.
  // Tracked paths go first, so a file that became a folder has left the index before the folder's files enter it.
  const unfiltered = { ...env, ...withoutFilters(drivers) };
  const gone = behindLink(root, tracked).map((path) => `${path}\0`).join("");
  if (gone) await gitRaw(root, ["update-index", "-z", "--force-remove", "--stdin"], unfiltered, signal, Buffer.from(gone, "latin1"));
  const present = gone ? await gitRaw(root, ["ls-files", "-z", "--cached"], env, signal) : tracked;
  await gitRaw(root, ["update-index", "-z", "--remove", "--stdin"], unfiltered, signal, present);
  const added = Buffer.from(untracked.toString("latin1").replaceAll("/\0", "\0"), "latin1");
  await gitRaw(root, ["update-index", "-z", "--add", "--stdin"], unfiltered, signal, added);
  return (await git(root, ["write-tree"], env, signal)).trim();
}

const revParse = async (root: string, rev: string, signal?: AbortSignal) =>
  (await git(root, ["rev-parse", "--verify", "--end-of-options", rev], undefined, signal)).trim();

export async function refs(root: string, base: string, signal?: AbortSignal) {
  return { base: await revParse(root, `${base}^{commit}`, signal), head: await revParse(root, "HEAD", signal) };
}

/**
 * Base, HEAD and tree of the live repository now, for comparing with a receipt after the review.
 * Throws when a ref moved while the tree was being built, since no single state was observed.
 */
export async function currentReceipt(root: string, base: string, signal?: AbortSignal): Promise<Receipt> {
  const dir = mkdtempSync(join(tmpdir(), "pi-review-check-"));
  try {
    const before = await refs(root, base, signal);
    const tree = await writeWorkingTree(root, await privateEnv(root, dir, signal), signal);
    const after = await refs(root, base, signal);
    if (after.base !== before.base || after.head !== before.head) throw new Error("a ref moved while the working tree was being read");
    return { ...before, tree };
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

export const sameReceipt = (a: Receipt, b: Receipt) => a.base === b.base && a.head === b.head && a.tree === b.tree;

/** Write every blob of `tree` under `dir` as git stored it: no smudge filter, no line-ending conversion. */
async function exportTree(root: string, env: Env, tree: string, dir: string, signal?: AbortSignal): Promise<void> {
  const entries = (await git(root, ["ls-tree", "-r", "-z", "--full-tree", tree], env, signal))
    .split("\0")
    .filter(Boolean)
    .map((line) => {
      const tab = line.indexOf("\t");
      const [mode, type, sha] = line.slice(0, tab).split(" ");
      return { mode, type, sha, path: line.slice(tab + 1) };
    })
    .filter((e) => e.type === "blob"); // a submodule is a commit id, not files
  const bad = entries.find((e) => e.path.includes("\uFFFD"));
  if (bad) throw new Error(`A path name is not valid UTF-8 (${bad.path}); the reviewer cannot copy it faithfully.`);
  if (entries.length === 0) return;
  const batch = await gitRaw(root, ["cat-file", "--batch"], env, signal, `${entries.map((e) => e.sha).join("\n")}\n`);
  let at = 0;
  for (const e of entries) {
    const eol = batch.indexOf(10, at);
    const [sha, , size] = batch.subarray(at, eol).toString("utf-8").split(" ");
    if (sha !== e.sha) throw new Error(`git cat-file returned ${sha} where ${e.sha} was expected`);
    const start = eol + 1;
    const end = start + Number(size);
    const file = join(dir, e.path);
    mkdirSync(dirname(file), { recursive: true });
    writeFileSync(file, batch.subarray(start, end)); // a symlink (120000) becomes a file holding its target
    if (e.mode === "100755") chmodSync(file, 0o755);
    at = end + 1;
  }
}

/** Git's own test for a binary file: a NUL in the first 8000 bytes. */
const isBinary = (blob: Buffer) => blob.subarray(0, 8000).includes(0);

/** The changed files whose lines the diff leaves out although neither version is binary. */
async function hiddenText(root: string, env: Env, baseSha: string, tree: string, signal?: AbortSignal): Promise<string[]> {
  const args = ["diff", "--raw", "--numstat", "-z", "--no-abbrev", "--no-renames", "--no-ext-diff", "--no-textconv", "--end-of-options", baseSha, tree];
  const records = (await git(root, args, env, signal)).split("\0");
  const blobs = new Map<string, string[]>();
  let i = 0;
  for (; records[i]?.startsWith(":"); i += 2) {
    const [oldMode, newMode, oldId, newId] = records[i].slice(1).split(" ");
    if (oldMode !== "160000" && newMode !== "160000") blobs.set(records[i + 1], [oldId, newId].filter((id) => !/^0+$/.test(id)));
  }
  const hidden: string[] = [];
  for (const record of records.slice(i)) {
    if (!record.startsWith("-\t-\t")) continue;
    const path = record.slice(4);
    const contents = await Promise.all((blobs.get(path) ?? []).map((id) => gitRaw(root, ["cat-file", "blob", id], env, signal)));
    if (!contents.some(isBinary)) hidden.push(path);
  }
  return hidden;
}

/**
 * Freeze the change under review. `base` comes from the model, so it is resolved with
 * `--end-of-options` and must name a commit. Throws when there is nothing to review or the
 * checkout is sparse (files outside the cone would look deleted), or when a file goes through a
 * clean filter such as Git LFS, which is never run. Limit: a change to line endings alone may not change the stored blobs.
 */
export async function takeSnapshot(root: string, base: string, signal?: AbortSignal): Promise<Snapshot> {
  const sparse = await git(root, ["config", "--bool", "--default", "false", "core.sparseCheckout"], undefined, signal);
  if (sparse.trim() === "true") throw new Error("This checkout is sparse; the reviewer cannot freeze files that are not on disk.");
  const tmp = mkdtempSync(join(tmpdir(), "pi-review-"));
  const dispose = () => rmSync(tmp, { recursive: true, force: true });
  try {
    const { base: baseSha, head } = await refs(root, base, signal);
    const env = await privateEnv(root, tmp, signal);
    const tree = await writeWorkingTree(root, env, signal);
    const diff = await git(root, ["diff", "--no-color", "--no-ext-diff", "--no-textconv", "--end-of-options", baseSha, tree], env, signal);
    if (!diff.trim()) throw new Error(`Nothing to review: the working tree matches ${base}.`);
    const hidden = await hiddenText(root, env, baseSha, tree, signal);
    const dir = join(tmp, "files");
    mkdirSync(dir);
    await exportTree(root, env, tree, dir, signal);
    return { dir, receipt: { base: baseSha, head, tree }, diff, hidden, dispose };
  } catch (e) {
    dispose();
    throw e;
  }
}
