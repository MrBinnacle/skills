import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { chmodSync, lstatSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve, sep } from "node:path";
import { asName } from "../shared/name";
import { findProgram, NO_FETCH, QUIET_GIT } from "../shared/program";
import { asData } from "../shared/text";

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
  /** Changed files whose lines `diff` leaves out, except a binary file of a known type. */
  hidden: string[];
  /** Submodules whose commit changed. The copy holds none of their files. */
  submodules: string[];
  dispose(): void;
}

type Env = Record<string, string>;
const MAX_OUTPUT = 256 * 1024 * 1024; // shortcut: whole outputs are buffered; stream them if a repository outgrows this
const TIMEOUT_MS = 10 * 60 * 1000;
// Settings of the repository must not hide an edit (ignoreStat) or write to it (splitIndex).
const GIT_OPTIONS = [...QUIET_GIT, ...NO_FETCH, "-c", "core.ignoreStat=false", "-c", "core.splitIndex=false"];
// No program that the repository names shapes a diff, and no setting leaves a submodule out of it or runs git inside one.
const DIFF = ["diff", "--no-color", "--no-ext-diff", "--no-textconv", "--submodule=short", "--ignore-submodules=none"];
// Nothing is fetched: for a missing object git would start the programs that the repository's remote names. The one protocol allowed has a name that no remote can know.
// A replacement ref must not swap the bytes that an object id names.
const GIT_ENV: Env = { GIT_NO_LAZY_FETCH: "1", GIT_ALLOW_PROTOCOL: `none-${randomBytes(8).toString("hex")}`, GIT_NO_REPLACE_OBJECTS: "1" };

function gitRaw(cwd: string, args: string[], env: Env | undefined, signal: AbortSignal | undefined, input?: string | Buffer): Promise<Buffer> {
  return new Promise((done, fail) => {
    const program = findProgram("git");
    if (!program) return fail(new Error("git was not found in any absolute folder on PATH. Install Git, or add its folder to PATH, then restart Pi."));
    // Started from Git's own folder, so nothing is looked up in the repository.
    const child = spawn(program, ["-C", cwd, ...GIT_OPTIONS, ...args], {
      cwd: dirname(program), env: { ...process.env, ...GIT_ENV, ...env }, signal, timeout: TIMEOUT_MS, windowsHide: true, stdio: ["pipe", "pipe", "pipe"],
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
      else {
        const missing = /transport '.*' not allowed|lazy fetching disabled|promisor/.test(err)
          ? " This clone lacks some of the files, and the review fetches nothing. If you trust the repository's remote, fetch them yourself, then review again." : "";
        fail(new Error(`git ${args[0]} failed: ${err.trim() ? asData(err.trim(), 600) : `exit ${code}`}${missing}`));
      }
    });
    child.stdin.end(input ?? "");
  });
}

const git = async (cwd: string, args: string[], env?: Env, signal?: AbortSignal) => (await gitRaw(cwd, args, env, signal)).toString("utf-8");

/** The name of every git setting in force. */
const settingKeys = async (root: string, signal?: AbortSignal) =>
  (await git(root, ["config", "--null", "--list", "--name-only"], undefined, signal)).split("\0");

/** `env` with git settings added to those it, or the caller's environment, already carries. They win over the repository's. */
function withSettings(env: Env, settings: [string, string][]): Env {
  const more: Env = { ...env };
  let n = Number(env.GIT_CONFIG_COUNT ?? process.env.GIT_CONFIG_COUNT) || 0;
  for (const [key, value] of settings) {
    more[`GIT_CONFIG_KEY_${n}`] = key;
    more[`GIT_CONFIG_VALUE_${n++}`] = value;
  }
  return { ...more, GIT_CONFIG_COUNT: String(n) };
}

/**
 * An index and an object directory under `dir`, so building the tree writes nothing to the live
 * repository: new blobs go to `dir`, and existing objects are read from the repository.
 * Git 2.54 and later run hooks written in the settings when an index is written, so each is off.
 */
async function privateEnv(root: string, dir: string, signal?: AbortSignal): Promise<Env> {
  const objects = resolve(root, (await git(root, ["rev-parse", "--git-path", "objects"], undefined, signal)).trim());
  mkdirSync(join(dir, "objects"), { recursive: true });
  const hooks = (await settingKeys(root, signal)).flatMap((key) => /^hook\.([^]*)\.[^.]*$/.exec(key)?.[1] ?? []);
  return withSettings({
    GIT_INDEX_FILE: join(dir, "index"),
    GIT_OBJECT_DIRECTORY: join(dir, "objects"),
    GIT_ALTERNATE_OBJECT_DIRECTORIES: objects,
  }, [...new Set(hooks)].map((name) => [`hook.${name}.enabled`, "false"]));
}

/** Names of the filter drivers that would start a program when git stores a file. */
async function filterDrivers(root: string, env: Env, signal?: AbortSignal): Promise<string[]> {
  const list = await git(root, ["config", "--null", "--list"], env, signal);
  const names = list.split("\0").map((entry) => /^filter\.([^\n]*)\.(?:clean|process)\n[^]/.exec(entry)?.[1]);
  return [...new Set(names.filter((n): n is string => n !== undefined))];
}

/** `env` with settings that leave every driver no program. */
const withoutFilters = (env: Env, drivers: string[]): Env =>
  withSettings(env, drivers.flatMap((d): [string, string][] => [[`filter.${d}.clean`, ""], [`filter.${d}.process`, ""], [`filter.${d}.required`, "false"]]));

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
      throw new Error(`${asName(attrs[i])} goes through the git filter ${asData(attrs[i + 2])}, a program that would run in your checkout. The reviewer runs none, so it cannot copy this file as git stores it, and it does not work in a project with such files, Git LFS included. Review this change another way.`);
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
  const unfiltered = withoutFilters(env, drivers);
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

/** The text of `path` in `commit`, or undefined when the commit has no such file. A link is followed inside the commit. */
export async function fileInCommit(root: string, commit: string, path: string, signal?: AbortSignal): Promise<string | undefined> {
  if (path.includes("\n")) throw new Error(`The folder of ${asData(path)} has a line break in its name. Rename it, then review again.`);
  if (!(await git(root, ["ls-tree", "-z", "--full-tree", commit, "--", path], undefined, signal))) return undefined;
  const found = await gitRaw(root, ["cat-file", "--batch", "--follow-symlinks"], undefined, signal, `${commit}:${path}\n`);
  const eol = found.indexOf(10);
  const [, type, size] = found.subarray(0, eol).toString("utf-8").split(" ");
  if (type !== "blob") throw new Error(`${asName(path)} in the review base ${commit.slice(0, 12)} cannot be read as a file of that commit. Commit it as a regular file, or fetch it if this clone lacks it, then review again.`);
  return found.subarray(eol + 1, eol + 1 + Number(size)).toString("utf-8");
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
  if (bad) throw new Error(`A path name is not valid UTF-8 (${asData(bad.path)}); the reviewer cannot copy it faithfully. Rename the file, then review again.`);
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
    if (!file.startsWith(dir + sep)) throw new Error(`The path ${asData(e.path)} leads out of the review copy. Rename the file, then review again.`); // `\\` separates folders on Windows
    mkdirSync(dirname(file), { recursive: true });
    writeFileSync(file, batch.subarray(start, end)); // a symlink (120000) becomes a file holding its target
    if (e.mode === "100755") chmodSync(file, 0o755);
    at = end + 1;
  }
}

/** Git's own test for a binary file: a NUL in the first 8000 bytes. */
const isBinary = (blob: Buffer) => blob.subarray(0, 8000).includes(0);

/** Types whose changed bytes a reader of the diff could not judge anyway. A program, a library or an archive is not one. */
const KNOWN_BINARY = /\.(?:png|jpe?g|gif|webp|avif|bmp|ico|icns|tiff?|heic|psd|mp3|wav|ogg|flac|m4a|aac|mp4|m4v|mov|webm|mkv|avi|ttf|otf|ttc|woff2?|eot|pdf)$/i;

/** The changed files whose lines the diff leaves out, and the changed submodules. */
async function leftOut(root: string, env: Env, baseSha: string, tree: string, signal?: AbortSignal): Promise<Pick<Snapshot, "hidden" | "submodules">> {
  const args = [...DIFF, "--raw", "--numstat", "-z", "--no-abbrev", "--no-renames", "--end-of-options", baseSha, tree];
  const records = (await git(root, args, env, signal)).split("\0");
  const blobs = new Map<string, string[]>();
  const submodules: string[] = [];
  let i = 0;
  for (; records[i]?.startsWith(":"); i += 2) {
    const [oldMode, newMode, oldId, newId] = records[i].slice(1).split(" ");
    if (oldMode === "160000" || newMode === "160000") submodules.push(records[i + 1]);
    else blobs.set(records[i + 1], [oldId, newId].filter((id) => !/^0+$/.test(id)));
  }
  const hidden: string[] = [];
  for (const record of records.slice(i)) {
    if (!record.startsWith("-\t-\t")) continue;
    const path = record.slice(4);
    if (KNOWN_BINARY.test(path)) {
      const contents = await Promise.all((blobs.get(path) ?? []).map((id) => gitRaw(root, ["cat-file", "blob", id], env, signal)));
      if (contents.some(isBinary)) continue;
    }
    hidden.push(path);
  }
  return { hidden, submodules };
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
    const diff = await git(root, [...DIFF, "--end-of-options", baseSha, tree], env, signal);
    if (!diff.trim()) throw new Error(`Nothing to review: the working tree matches ${asName(base)}.`);
    const missed = await leftOut(root, env, baseSha, tree, signal);
    const dir = join(tmp, "files");
    mkdirSync(dir);
    await exportTree(root, env, tree, dir, signal);
    return { dir, receipt: { base: baseSha, head, tree }, diff, ...missed, dispose };
  } catch (e) {
    dispose();
    throw e;
  }
}
