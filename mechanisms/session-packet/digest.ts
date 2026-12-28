/**
 * One hash over what `git status` cannot tell apart: the bytes behind each path it names. The same
 * tree gives the same value here and in validate_packet.py (`tree_digest`); both are tested
 * against skills/engineering/im-up/fixture-tree-digest.md.
 *
 * Git is asked only for its index and its lists of names, which runs no clean filter, diff driver
 * or fsmonitor hook and writes no index. This module reads the bytes itself. Every tracked file is
 * read, not only the ones git calls modified: without the filters git cannot say which those are.
 */
import { createHash } from "node:crypto";
import { existsSync, type BigIntStats, readFileSync, readlinkSync } from "node:fs";
import { posix, relative, resolve, sep } from "node:path";
import { TREE_DIGEST } from "./packet";
import { type Exec, git, isInsideRelative, standing } from "./repo";

/** Bytes one digest reads. A file that does not fit is held by its size and modification time. */
export const DIGEST_LIMIT = 256 * 1024 * 1024;

export interface TreeDigest {
  value: string;
  /** Every file on disk that went in, with the time (ms) its content or mode last changed. */
  files: { name: string; changed: number }[];
  /** Files held by size and time only, because the limit was reached. */
  unread: number;
}

interface Budget {
  left: bigint;
  unread: number;
}

const ESCAPES: Record<string, string> = { a: "\x07", b: "\b", f: "\f", n: "\n", r: "\r", t: "\t", v: "\v" };

/** The bytes of a name as git prints it. With core.quotePath the output is ASCII, so no decoding can damage it. */
function nameBytes(printed: string): Buffer {
  if (!printed.startsWith('"')) return Buffer.from(printed, "latin1");
  const raw = printed.slice(1, -1).replace(/\\([0-7]{3}|.)/g, (_, c: string) =>
    c.length === 3 ? String.fromCharCode(Number.parseInt(c, 8)) : ESCAPES[c] ?? c);
  return Buffer.from(raw, "latin1");
}

async function lines(exec: Exec, top: string, ...args: string[]): Promise<string[]> {
  const result = await exec("git", ["--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "core.quotePath=true", ...args], { cwd: top });
  if (result.code !== 0) throw new Error(result.stderr.trim() || `git ${args[0]} failed`);
  return result.stdout.split("\n").filter(Boolean);
}

/** `excludes` are relative to `repoRoot`; one outside the repository excludes nothing. */
export async function treeDigest(
  exec: Exec, repoRoot: string, excludes: readonly string[] = [], budget: Budget = { left: BigInt(DIGEST_LIMIT), unread: 0 },
): Promise<TreeDigest> {
  const top = await git(exec, repoRoot, "rev-parse", "--show-toplevel");
  const prefix = await git(exec, repoRoot, "rev-parse", "--show-prefix");
  const skipped = excludes
    .map((path) => relative(repoRoot, resolve(repoRoot, path)).split(sep).join("/"))
    .filter(isInsideRelative)
    .map((path) => Buffer.from(posix.join(prefix, path)).toString("latin1"));
  const kept = (key: string) => !skipped.some((path) => key === path || key.startsWith(`${path}/`));

  // Names are keyed as latin1 text, one character for each byte, so they sort by byte.
  const hash = createHash("sha256");
  const paths = new Set<string>();
  const submodules = new Set<string>();
  for (const line of await lines(exec, top, "ls-files", "-s")) {
    const tab = line.indexOf("\t");
    const key = nameBytes(line.slice(tab + 1)).toString("latin1");
    if (!kept(key)) continue;
    hash.update(`${line.slice(0, tab)} ${key}\0`, "latin1");
    paths.add(key);
    if (line.startsWith("160000 ")) submodules.add(key);
  }
  for (const line of await lines(exec, top, "ls-files", "-o", "--exclude-standard")) {
    const key = nameBytes(line).toString("latin1").replace(/\/$/, "");
    if (kept(key)) paths.add(key);
  }
  hash.update("\0");

  const linked = new Map<string, boolean>();
  const files: TreeDigest["files"] = [];
  for (const key of [...paths].sort((a, b) => (a < b ? -1 : 1))) {
    const name = Buffer.from(key, "latin1").toString("utf-8");
    const path = Buffer.concat([Buffer.from(`${top}/`), Buffer.from(key, "latin1")]);
    let stat: BigIntStats | undefined;
    let held: string;
    try {
      stat = behindLink(top, key, linked) ? undefined : standing(path);
      if (!stat) held = "missing";
      else if (stat.isDirectory()) held = submodules.has(key) ? await submodule(exec, `${top}/${name}`, budget) : "directory";
      else if (stat.isSymbolicLink()) held = `link ${sha256(readlinkSync(path, { encoding: "buffer" }))}`;
      else if (stat.isFile()) held = `${executable(stat) ? "executable" : "file"} ${fileContent(path, stat, budget)}`;
      else held = "other";
    } catch (e) {
      throw new Error(`cannot read ${name}, so a later change to it could not be seen: ${(e as Error).message}`);
    }
    if (stat) files.push({ name, changed: Number(stat.mtimeMs > stat.ctimeMs ? stat.mtimeMs : stat.ctimeMs) });
    hash.update(`${key}\0${held}\0`, "latin1");
  }
  return { value: `v1:${hash.digest("hex")}`, files, unread: budget.unread };
}

/**
 * Whether a folder on the way to `key` is a link. Git holds such a file for deleted, and what lies
 * behind the link is not the repository's. `known` keeps the answer for each folder.
 */
function behindLink(top: string, key: string, known: Map<string, boolean>): boolean {
  const parent = key.slice(0, Math.max(key.lastIndexOf("/"), 0));
  if (parent === "") return false;
  let linked = known.get(parent);
  if (linked === undefined) {
    const path = Buffer.concat([Buffer.from(`${top}/`), Buffer.from(parent, "latin1")]);
    linked = behindLink(top, parent, known) || (standing(path)?.isSymbolicLink() ?? false);
    known.set(parent, linked);
  }
  return linked;
}

const sha256 = (bytes: Buffer): string => createHash("sha256").update(bytes).digest("hex");

/** Git's own rule, the owner's bit. Windows has no such bit, and its runtimes invent different ones. */
const executable = (stat: BigIntStats): boolean => process.platform !== "win32" && (stat.mode & 0o100n) !== 0n;

function fileContent(path: Buffer, stat: BigIntStats, budget: Budget): string {
  if (stat.size > budget.left) {
    budget.unread++;
    return `unread ${stat.size} ${stat.mtimeNs / 1_000_000n}`;
  }
  budget.left -= stat.size;
  return sha256(readFileSync(path));
}

async function submodule(exec: Exec, path: string, budget: Budget): Promise<string> {
  if (!existsSync(`${path}/.git`)) return "directory";
  const head = (await exec("git", ["rev-parse", "--verify", "--quiet", "HEAD"], { cwd: path })).stdout.trim();
  return `submodule ${head} ${(await treeDigest(exec, path, [], budget)).value}`;
}

/** What a packet's `tree_digest` says about the tree now. Call it only when `git status` still reads as recorded. */
export async function compareTree(args: {
  recorded: unknown;
  /** The packet has the key at all. A packet from before it existed has not. */
  present: boolean;
  createdAt: unknown;
  exec: Exec;
  repoRoot: string;
  excludes: readonly string[];
}): Promise<{ errors: string[]; notes: string[] }> {
  const { recorded, exec, repoRoot } = args;
  if (!args.present) {
    return { errors: [], notes: ["this packet has no tree_digest, so a later edit to a file that was already changed at the close cannot be seen"] };
  }
  // validateStructure refuses a malformed value.
  if (typeof recorded !== "string" || !TREE_DIGEST.test(recorded)) return { errors: [], notes: [] };
  const now = await treeDigest(exec, repoRoot, args.excludes);
  const notes = now.unread
    ? [`${now.unread} file(s) were compared by size and modification time only: tree_digest reads at most ${DIGEST_LIMIT / 1024 / 1024} MB`]
    : [];
  if (now.value === recorded) return { errors: [], notes };
  // A time in whole seconds was cut off, so count from the end of that second: name no innocent file.
  const created = String(args.createdAt);
  const since = Date.parse(created) + (created.includes(".") ? 0 : 1000);
  const names = now.files.filter((file) => file.changed >= since).map((file) => file.name);
  const more = names.length > 5 ? ` and ${names.length - 5} more` : "";
  const named = names.length ? ` Files written since then: ${names.slice(0, 5).join(", ")}${more}.` : "";
  return {
    errors: [`tree drift: the uncommitted content is not what it was when the packet was written.${named} Put it back, or close again.`],
    notes,
  };
}
