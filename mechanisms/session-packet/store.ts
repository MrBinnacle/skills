/**
 * Where packets live. The dir store is files in `config.dir`. The branch store (opt-in) commits
 * each packet to an orphan branch through a private worktree and pushes it to origin, so a packet
 * reaches the next machine without entering the code history. No Pi imports.
 */
import { createHash } from "node:crypto";
import { appendFileSync, existsSync, mkdirSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, isAbsolute, join, relative, resolve, sep } from "node:path";
import { readRegularFile } from "../shared/config";
import { asData } from "../shared/text";
import { publishScan } from "./packet";
import { dirPackets, type Exec, type ExecResult, git, isInsideRelative, isPacketName, leadsOutside, networkGit, PACKET_LIMIT, packetNames, shell, type StoredPacket } from "./repo";
import type { PacketConfig } from "./settings";

export type ResolvedStore = { kind: "dir"; dir: string } | { kind: "branch"; ref: string; worktree: string };

export function resolveStore(repoRoot: string, config: PacketConfig): ResolvedStore {
  const store = config.store ?? { kind: "dir" };
  return store.kind === "branch"
    ? { kind: "branch", ref: store.ref, worktree: resolve(repoRoot, store.worktree) }
    : { kind: "dir", dir: resolve(repoRoot, config.dir) };
}

/** Paths the status_porcelain comparison leaves out: the packet dir, and the store's worktree. */
export function statusExcludes(config: PacketConfig): string[] {
  return config.store?.kind === "branch" ? [config.dir, config.store.worktree] : [config.dir];
}

export interface PacketListing {
  /** Newest first by name. */
  packets: StoredPacket[];
  /** Receive-mode notes: a failed fetch, an unpushed store. */
  notes: string[];
}

const run = (exec: Exec, cwd: string, ...args: string[]): Promise<ExecResult> => exec("git", args, { cwd });
const firstLine = (result: ExecResult) => result.stderr.trim().split(/\r?\n/)[0] || `exit ${result.code}`;
const refExists = async (exec: Exec, cwd: string, ref: string) => (await run(exec, cwd, "rev-parse", "--verify", "--quiet", ref)).code === 0;

/** Update origin/<ref>. A store origin does not have yet is not a failure. `again` also gets the files a partial clone left out. */
async function fetchStore(exec: Exec, cwd: string, ref: string, again = false): Promise<string | undefined> {
  const result = await networkGit(exec, cwd, "fetch", "-q", "--no-filter", ...(again ? ["--refetch"] : []), "origin", `+refs/heads/${ref}:refs/remotes/origin/${ref}`);
  if (result.code === 0 || /couldn't find remote ref/i.test(result.stderr)) return undefined;
  return `store fetch failed, reading the local copy: ${firstLine(result)}`;
}

interface TreeEntry {
  mode: string;
  oid: string;
  name: string;
}

/** What the top folder of `ref` holds, read without checking anything out. */
async function treeEntries(exec: Exec, cwd: string, ref: string): Promise<TreeEntry[]> {
  const listed = await run(exec, cwd, "ls-tree", "-z", "--full-tree", ref);
  if (listed.code !== 0) throw new Error(`cannot list ${ref}: ${firstLine(listed)}`);
  return listed.stdout.split("\0").filter(Boolean).map((line) => {
    const [mode, , oid] = line.split(/[ \t]/, 3);
    return { mode, oid, name: line.slice(line.indexOf("\t") + 1) };
  });
}

const isFile = ({ mode }: TreeEntry): boolean => mode === "100644" || mode === "100755";

/** The text of a stored packet. */
async function readBlob(exec: Exec, cwd: string, ref: string, oid: string): Promise<string> {
  let size = await run(exec, cwd, "cat-file", "-s", oid);
  if (size.code !== 0 && !(await fetchStore(exec, cwd, ref, true))) size = await run(exec, cwd, "cat-file", "-s", oid);
  if (size.code !== 0) throw new Error(firstLine(size));
  if (Number(size.stdout) > PACKET_LIMIT) throw new Error(`larger than ${PACKET_LIMIT} bytes`);
  const result = await run(exec, cwd, "cat-file", "blob", oid);
  if (result.code !== 0) throw new Error(firstLine(result));
  return result.stdout;
}

/** Stored packets, newest first. The branch store reads its local branch and origin's, after a fetch. */
export async function listPackets(args: { repoRoot: string; config: PacketConfig; exec: Exec }): Promise<PacketListing> {
  const { repoRoot, exec } = args;
  const store = resolveStore(repoRoot, args.config);
  const notes: string[] = [];
  if (store.kind === "dir") return { packets: dirPackets(repoRoot, store.dir, notes), notes };

  const fetchNote = await fetchStore(exec, repoRoot, store.ref);
  if (fetchNote) notes.push(fetchNote);
  const local = `refs/heads/${store.ref}`;
  const remote = `refs/remotes/origin/${store.ref}`;
  const hasLocal = await refExists(exec, repoRoot, local);
  const hasRemote = await refExists(exec, repoRoot, remote);
  const byName = new Map<string, StoredPacket>();
  for (const [full, label, present] of [[local, store.ref, hasLocal], [remote, `origin/${store.ref}`, hasRemote]] as const) {
    if (!present) continue;
    const entries = await treeEntries(exec, repoRoot, full);
    for (const name of packetNames(entries.map((entry) => ({ name: entry.name, file: isFile(entry) })), notes)) {
      if (byName.has(name)) continue;
      const { oid } = entries.find((entry) => entry.name === name)!;
      byName.set(name, {
        name,
        source: `${label}:${name}`,
        read: () => readBlob(exec, repoRoot, store.ref, oid).catch((e: Error) => {
          throw new Error(`cannot read ${label}:${name}: ${e.message}`);
        }),
      });
    }
  }
  if (hasLocal && !hasRemote) notes.push(`packet unpushed: store branch ${store.ref} has no copy on origin`);
  if (hasLocal && hasRemote) {
    const ahead = Number(await git(exec, repoRoot, "rev-list", "--count", `${remote}..${local}`));
    if (ahead > 0) notes.push(`packet unpushed: ${ahead} store commit(s) on ${store.ref} are not on origin/${store.ref}`);
  }
  const packets = [...byName.values()].sort((a, b) => (a.name < b.name ? 1 : a.name > b.name ? -1 : 0));
  return { packets, notes };
}

const MIN_GIT = [2, 42] as const;

async function requireOrphanCapableGit(exec: Exec, repoRoot: string): Promise<void> {
  const result = await run(exec, repoRoot, "--version");
  const match = /(\d+)\.(\d+)(?:\.\d+)?/.exec(result.stdout);
  const major = Number(match?.[1]);
  const minor = Number(match?.[2]);
  if (!match || major < MIN_GIT[0] || (major === MIN_GIT[0] && minor < MIN_GIT[1])) {
    throw new Error(
      `the branch store needs git ${MIN_GIT.join(".")} or later (git worktree add --orphan); found ${match?.[0] ?? (result.stdout.trim() || "no git version")}`,
    );
  }
}

/** Keep a worktree inside the repository out of `git status` and out of a `git add -A`. */
async function excludeLocally(exec: Exec, repoRoot: string, worktree: string): Promise<void> {
  const rel = relative(repoRoot, worktree).split(sep).join("/");
  if (!isInsideRelative(rel)) return;
  const file = join(resolve(repoRoot, await git(exec, repoRoot, "rev-parse", "--git-common-dir")), "info", "exclude");
  const line = `/${rel}/`;
  const current = existsSync(file) ? readRegularFile(file) : "";
  if (current.split(/\r?\n/).includes(line)) return;
  mkdirSync(dirname(file), { recursive: true });
  appendFileSync(file, `${current && !current.endsWith("\n") ? "\n" : ""}${line}\n`);
}

type BranchStore = Extract<ResolvedStore, { kind: "branch" }>;

/** The path as the filesystem spells it, so two spellings of one directory compare equal. */
function real(path: string): string {
  try {
    return realpathSync.native(path);
  } catch {
    return resolve(path);
  }
}

/**
 * Where a push to origin from `cwd` goes. Git resolves a relative URL against the worktree it runs
 * in, so the same setting can name one repository from the project and another from the store.
 */
async function pushUrls(exec: Exec, cwd: string): Promise<string[]> {
  const result = await run(exec, cwd, "remote", "get-url", "--push", "--all", "origin");
  if (result.code !== 0) return [];
  const local = (url: string) => !isAbsolute(url) && !/^[^/\\]*:/.test(url);
  return result.stdout.split(/\r?\n/).filter(Boolean).map((url) => (local(url) ? real(resolve(cwd, url)) : url));
}

/**
 * Why `worktree` is not this project's own store, or undefined when it is. A branch name is not an
 * identity: another project's store, or a private clone, can sit at the configured path on a branch
 * of the same name, and the packet would then be committed and pushed there. The worktree must be
 * registered in this repository on the store branch, share its git directory, and push where this
 * project pushes.
 */
async function storeMismatch(exec: Exec, repoRoot: string, store: BranchStore): Promise<string | undefined> {
  const { ref, worktree } = store;
  const branch = (await run(exec, worktree, "branch", "--show-current")).stdout.trim();
  if (branch !== ref) return `the branch store worktree ${worktree} is on ${branch || "a detached HEAD"}, not ${ref}`;
  const commonDir = async (cwd: string) => {
    const result = await run(exec, cwd, "rev-parse", "--path-format=absolute", "--git-common-dir");
    return result.code === 0 ? real(result.stdout.trim()) : undefined;
  };
  const [own, theirs] = [await commonDir(repoRoot), await commonDir(worktree)];
  if (!own || own !== theirs) {
    return `the branch store worktree ${worktree} belongs to another repository (${theirs ?? "unreadable"}), not to this project's (${own ?? "unreadable"}). ` +
      "Point sessionPacket.store.worktree at a path of this project's own";
  }
  const listed = (await git(exec, repoRoot, "worktree", "list", "--porcelain")).split(/\r?\n/)
    .flatMap((line) => (line.startsWith("worktree ") ? [real(line.slice("worktree ".length))] : []));
  if (!listed.includes(real(worktree))) return `the branch store worktree ${worktree} is not a registered worktree of this repository`;
  const [project, private_] = [await pushUrls(exec, repoRoot), await pushUrls(exec, worktree)];
  if (project.join("\n") !== private_.join("\n")) {
    return `a push from the branch store worktree ${worktree} goes to a different origin than a push from this project does. ` +
      "Give both the same absolute origin URL";
  }
  return undefined;
}

/**
 * Why nothing is published on top of `ref`, or undefined. The store branch holds packets, and at
 * most a README.md: anything else means it is some other branch, or that someone else put a file there.
 */
async function foreignFiles(exec: Exec, cwd: string, ref: string): Promise<string | undefined> {
  const foreign = (await treeEntries(exec, cwd, ref)).filter((entry) => !isFile(entry) || !(isPacketName(entry.name) || entry.name === "README.md"));
  if (!foreign.length) return undefined;
  return `the store branch ${ref.replace(/^refs\/(?:heads|remotes)\//, "")} holds more than packets: ${foreign.slice(0, 3).map(({ name }) => asData(name, 80)).join(", ")}. ` +
    "Remove those from the branch, or name a branch of its own in sessionPacket.store.ref";
}

/**
 * Make the store's private worktree if it is absent: from the local store branch, else from
 * origin's, else as a new orphan branch. No file of the branch is checked out: others can write to
 * it, and git acts on some files. Throws unless the worktree is this project's own store and the
 * branch holds packets only.
 */
export async function ensureStoreWorktree(args: { repoRoot: string; store: BranchStore; exec: Exec }): Promise<void> {
  const { repoRoot, store, exec } = args;
  const { ref, worktree } = store;
  const [local, remote] = [`refs/heads/${ref}`, `refs/remotes/origin/${ref}`];
  const check = async () => {
    const wrong = await storeMismatch(exec, repoRoot, store);
    if (wrong) throw new Error(wrong);
  };
  const checkFiles = async () => {
    for (const tip of [local, remote]) {
      const wrong = (await refExists(exec, repoRoot, tip)) && (await foreignFiles(exec, repoRoot, tip));
      if (wrong) throw new Error(wrong);
    }
  };
  if (existsSync(join(worktree, ".git"))) {
    await check();
    return checkFiles();
  }
  const outside = leadsOutside(repoRoot, worktree);
  if (outside) throw new Error(outside);
  await requireOrphanCapableGit(exec, repoRoot);
  await excludeLocally(exec, repoRoot, worktree);
  await run(exec, repoRoot, "worktree", "prune");
  await fetchStore(exec, repoRoot, ref);
  await checkFiles();
  if (await refExists(exec, repoRoot, local)) await git(exec, repoRoot, "worktree", "add", "-q", "--no-checkout", worktree, ref);
  else if (await refExists(exec, repoRoot, remote)) {
    await git(exec, repoRoot, "worktree", "add", "-q", "--no-checkout", "--track", "-b", ref, worktree, `origin/${ref}`);
  } else await git(exec, repoRoot, "worktree", "add", "-q", "--orphan", "-b", ref, worktree);
  await check();
}

/** Absolute paths that name this machine or its user. A packet on the store branch carries none. */
export function ownFolders(repoRoot: string, store: BranchStore): string[] {
  return [repoRoot, store.worktree, homedir()].flatMap((path) => [path, real(path)]);
}

/** The id git gives these bytes as a file, in the hash of `like`. */
const blobId = (text: string, like: string): string => {
  const bytes = Buffer.from(text, "utf-8");
  return createHash(like.length === 64 ? "sha256" : "sha1").update(`blob ${bytes.length}\0`).update(bytes).digest("hex");
};

/**
 * Commit `added` on top of `base` (none: the first commit) and move the store branch there from
 * `old`. Only git's index and object store are used: no file is checked out, so nothing the branch
 * carries takes effect. The commit is made only when it holds exactly the files of `base` and `added`.
 */
async function commitOn(args: { exec: Exec; worktree: string; ref: string; base?: string; old?: string; added: readonly TreeEntry[]; message: string }): Promise<void> {
  const { exec, worktree, ref, base, added } = args;
  const listed = (entries: readonly TreeEntry[]) => entries.map(({ mode, oid, name }) => `${mode} ${oid} ${name}`).sort().join("\0");
  await git(exec, worktree, "read-tree", base ?? "--empty");
  await git(exec, worktree, "update-index", "--add", ...added.flatMap(({ mode, oid, name }) => ["--cacheinfo", `${mode},${oid},${name}`]));
  const tree = await git(exec, worktree, "write-tree");
  const names = new Set(added.map(({ name }) => name));
  const kept = base ? (await treeEntries(exec, worktree, base)).filter(({ name }) => !names.has(name)) : [];
  if (listed(await treeEntries(exec, worktree, tree)) !== listed([...kept, ...added])) throw new Error("the commit would hold other files than the packets");
  const commit = await git(exec, worktree, "commit-tree", tree, ...(base ? ["-p", base] : []), "-m", args.message);
  await git(exec, worktree, "update-ref", `refs/heads/${ref}`, commit, args.old ?? "0".repeat(commit.length));
}

export interface PublishResult {
  /** pushed: on origin. unpushed: committed locally only. refused: the scan blocked the commit. failed: the commit itself failed. */
  status: "pushed" | "unpushed" | "refused" | "failed";
  message: string;
}

/** The files that `mine` added or changed since it parted from `theirs`. */
async function onlyIn(exec: Exec, cwd: string, mine: string, theirs: string): Promise<TreeEntry[]> {
  const fork = (await run(exec, cwd, "merge-base", mine, theirs)).stdout.trim();
  const shared = fork ? await treeEntries(exec, cwd, fork) : [];
  const newer = await treeEntries(exec, cwd, theirs);
  const at = (entries: TreeEntry[], name: string) => entries.find((entry) => entry.name === name)?.oid;
  return (await treeEntries(exec, cwd, mine)).filter(({ name, oid }) => {
    if (oid === at(shared, name) || oid === at(newer, name)) return false;
    if (at(newer, name) !== at(shared, name)) throw new Error(`${name} was changed on both sides`);
    return true;
  });
}

/**
 * Commit an accepted packet to the store branch and push it. The bytes committed are the bytes
 * validated: `text` (the bytes produce mode accepted) is scanned, the project's own publishChecks
 * run on the file, and the file must still hold exactly `text` after them. The worktree is checked
 * before anything is written and before each push, because it can be moved or replaced after the
 * close made it. A failed push never refuses. When origin has newer packets, the local ones are
 * committed again on top of them; that cannot conflict, because every packet file name is unique.
 */
export async function publishPacket(args: {
  repoRoot: string;
  config: PacketConfig;
  path: string;
  /** The packet text that was validated. Absent, the file as it is now is what gets committed. */
  text?: string;
  exec: Exec;
}): Promise<PublishResult> {
  const { exec, repoRoot } = args;
  const store = resolveStore(repoRoot, args.config);
  if (store.kind !== "branch") throw new Error("publishPacket needs a branch store");
  const { ref, worktree } = store;
  const [local, remote] = [`refs/heads/${ref}`, `refs/remotes/origin/${ref}`];
  const name = basename(args.path);
  const message = `session-packet: ${name}`;
  const refuse = (why: string): PublishResult => ({ status: "refused", message: `refusing to commit ${name} to ${ref}: ${why}` });
  const moved = () => storeMismatch(exec, repoRoot, store);
  const tipOf = async (full: string) => ((await refExists(exec, worktree, full)) ? git(exec, worktree, "rev-parse", "--verify", full) : undefined);

  let wrong = await moved();
  if (wrong) return refuse(`${wrong}. Nothing was committed or pushed.`);
  const text = args.text ?? readRegularFile(args.path, PACKET_LIMIT);
  const leaks = publishScan(text, ownFolders(repoRoot, store));
  if (leaks.length) return refuse(`${leaks.join("; ")}. Remove it from the packet and close again.`);
  for (const check of args.config.publishChecks ?? []) {
    // The path is an argument of sh, so no character in it is read as part of the command.
    const result = await shell(exec, repoRoot, `SESSION_PACKET=$1; export SESSION_PACKET; ${check.command}`, args.path.replaceAll("\\", "/"));
    if (result.code !== 0) {
      const output = `${result.stdout}${result.stderr}`.trim().slice(-2000);
      return refuse(`the publish check ${JSON.stringify(check.name)} failed (exit ${result.code}). Correct what it names and close again.${output ? `\n${output}` : ""}`);
    }
  }
  const oid = await git(exec, worktree, "hash-object", "-w", "--no-filters", "--", args.path);
  if (oid !== blobId(text, oid)) {
    return refuse("the packet file changed since it was validated. Close again so the bytes committed are the bytes validated.");
  }
  wrong = await moved();
  if (wrong) return refuse(`${wrong}. Nothing was committed or pushed.`);
  const base = await tipOf(local);
  const foreign = base && (await foreignFiles(exec, worktree, local));
  if (foreign) return refuse(foreign);
  try {
    await commitOn({ exec, worktree, ref, base, old: base, added: [{ mode: "100644", oid, name }], message });
  } catch (e) {
    return { status: "failed", message: `store commit of ${name} failed: ${(e as Error).message}` };
  }

  // --no-verify: the repository's hooks are written for the code tree, and in this orphan tree (no
  // hook config) they fail every push. The scan and the publishChecks above are the gate instead.
  const push = () => networkGit(exec, worktree, "push", "--no-verify", "-q", "-u", "origin", `${local}:${local}`);
  const unpushed = (why: string): PublishResult => ({
    status: "unpushed",
    message: `packet ${name} committed to ${ref} but unpushed: ${why}. The next open reports it unpushed; push ${ref} when origin is reachable.`,
  });
  wrong = await moved();
  if (wrong) return unpushed(wrong);
  const first = await push();
  if (first.code === 0) return { status: "pushed", message: `packet ${name} committed to ${ref} and pushed to origin` };
  if (await fetchStore(exec, worktree, ref)) return unpushed(firstLine(first));
  try {
    const [mine, theirs] = [await tipOf(local), await tipOf(remote)];
    if (!mine || !theirs || (await run(exec, worktree, "merge-base", "--is-ancestor", theirs, mine)).code === 0) return unpushed(firstLine(first));
    const other = await foreignFiles(exec, worktree, remote);
    if (other) return unpushed(other);
    await commitOn({ exec, worktree, ref, base: theirs, old: mine, added: await onlyIn(exec, worktree, mine, theirs), message });
  } catch (e) {
    return unpushed(`the packets could not be put on top of origin/${ref}: ${(e as Error).message}`);
  }
  wrong = await moved();
  if (wrong) return unpushed(wrong);
  const second = await push();
  if (second.code !== 0) return unpushed(firstLine(second));
  return { status: "pushed", message: `packet ${name} committed to ${ref} and pushed to origin on top of the newer packets there` };
}
