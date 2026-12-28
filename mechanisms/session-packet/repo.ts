/**
 * Assertions a packet makes about a repository, checked against the live tree. No Pi imports:
 * process execution is injected as `Exec` (same shape as Pi's `pi.exec`) so tests run real git
 * or a fake.
 */
import { createHash } from "node:crypto";
import { type BigIntStats, existsSync, lstatSync, readdirSync, readFileSync, readlinkSync, realpathSync, statSync } from "node:fs";
import { dirname, isAbsolute, join, relative, resolve, sep } from "node:path";
import { readRegularFile } from "../shared/config";
import { followInside } from "../shared/inside";
import { asData } from "../shared/text";
import { compareTree } from "./digest";
import { checkMovedHead, type SquashMergeProbe } from "./head";
import { extract, type Manifest } from "./packet";
import type { HeadPolicy } from "./settings";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export interface ExecResult {
  code: number;
  stdout: string;
  stderr: string;
  /** Set by Pi's exec when it killed the child (a timeout); the code is then 0 and means nothing. */
  killed?: boolean;
}
export type Exec = ((command: string, args: string[], options: { cwd: string; timeout?: number }) => Promise<ExecResult>) & {
  /** The shell `shell()` runs a command line through, as a path or a name on PATH; `sh` when unset. */
  shell?: string;
};

/** How long a call that reaches the network (git fetch, ls-remote, push; gh) may run. */
export const NETWORK_TIMEOUT_MS = 30_000;
/** How long a receiver check or claim probe may run: long enough for a test suite, not for a hang on a lock or a prompt. */
export const CHECK_TIMEOUT_MS = 600_000;
/** The exit code a timed-out call reports, as coreutils `timeout` does. */
export const TIMED_OUT_CODE = 124;

/**
 * Run a command with a timeout. A killed child is reported as a failure carrying "timed out",
 * never read as success: Pi's exec resolves it with code 0.
 */
async function execTimed(exec: Exec, command: string, args: string[], cwd: string, timeout: number): Promise<ExecResult> {
  const result = await exec(command, args, { cwd, timeout });
  if (!result.killed) return result;
  return { code: TIMED_OUT_CODE, stdout: result.stdout, stderr: `${command} timed out after ${timeout / 1000}s` };
}

/** Run a command that reaches the network. */
export function execNetwork(exec: Exec, command: string, args: string[], cwd: string): Promise<ExecResult> {
  return execTimed(exec, command, args, cwd, NETWORK_TIMEOUT_MS);
}

/**
 * The argv of a git call that reaches origin: no credential prompt, no askpass helper, no ssh
 * password prompt. A prompt with no terminal to answer it hangs the session instead of failing.
 */
export function networkGitArgs(args: readonly string[]): string[] {
  return ["-c", "credential.interactive=never", "-c", "core.askPass=", "-c", "core.sshCommand=ssh -o BatchMode=yes", ...args];
}

/** Every git fetch, ls-remote and push goes through here. */
export function networkGit(exec: Exec, cwd: string, ...args: string[]): Promise<ExecResult> {
  return execNetwork(exec, "git", networkGitArgs(args), cwd);
}

/** A full object id: 40 hex (SHA-1) or 64 hex (SHA-256). Not an abbreviation, a ref or a revision. */
export const FULL_OBJECT_ID = /^(?:[0-9a-f]{40}|[0-9a-f]{64})$/;

/** Whether `name` is a valid branch name. A glob such as `*` is not. */
export async function isBranchName(exec: Exec, cwd: string, name: string): Promise<boolean> {
  if (!name || name.startsWith("-")) return false;
  return (await exec("git", ["check-ref-format", `refs/heads/${name}`], { cwd })).code === 0;
}

export async function git(exec: Exec, cwd: string, ...args: string[]): Promise<string> {
  const result = await exec("git", args, { cwd });
  if (result.code !== 0) throw new Error(result.stderr.trim() || `git ${args.join(" ")} failed`);
  return result.stdout.trim();
}

/** HEAD, branch, and each tracked file that differs from HEAD with what it holds. */
export type RepoIdentity = readonly [head: string, branch: string, changes: ReadonlyMap<string, string>];

/** The revision and tracked content a verdict binds to. */
export async function repoIdentity(exec: Exec, cwd: string): Promise<RepoIdentity> {
  return [
    await git(exec, cwd, "rev-parse", "HEAD"), await git(exec, cwd, "branch", "--show-current"), await trackedChanges(exec, cwd),
  ];
}

/** What stands at `path` itself, or nothing. A folder above it that became a file leaves nothing there, which Node reports as ENOTDIR. */
export function standing(path: string | Buffer): BigIntStats | undefined {
  try {
    return lstatSync(path, { bigint: true, throwIfNoEntry: false });
  } catch (e) {
    if ((e as NodeJS.ErrnoException).code === "ENOTDIR") return undefined;
    throw e;
  }
}

/**
 * Tracked files whose working copy differs from HEAD, or that git was told not to look at
 * (assume-unchanged, skip-worktree), each with its mode and a hash of its bytes. Only a regular
 * file is read: a pipe or a device would block the read.
 * The hash is what shows a second edit to a file that was already modified (MRB-372).
 */
async function trackedChanges(exec: Exec, cwd: string): Promise<Map<string, string>> {
  const top = await git(exec, cwd, "rev-parse", "--show-toplevel");
  const diff = await exec("git", ["diff", "--name-only", "--no-relative", "--no-ext-diff", "-z", "HEAD"], { cwd });
  if (diff.code !== 0) throw new Error(diff.stderr.trim() || "git diff failed");
  // `ls-files -v` marks assume-unchanged with a lower-case letter and skip-worktree with S.
  const hidden = (await git(exec, top, "ls-files", "-v", "-z")).split("\0").filter((entry) => /^[a-zS] /.test(entry)).map((entry) => entry.slice(2));
  const real = realpathSync.native(top);
  const changes = new Map<string, string>();
  for (const name of [...diff.stdout.split("\0").filter(Boolean), ...hidden]) {
    const path = join(top, name);
    let held = "deleted";
    // Git counts a file as gone when a folder above it became a link.
    const stat = followInside(top, dirname(name))?.path === join(real, dirname(name)) ? standing(path) : undefined;
    if (stat?.isDirectory()) held = `submodule ${(await exec("git", ["rev-parse", "HEAD"], { cwd: path })).stdout.trim()}`;
    else if (stat) {
      const bytes = stat.isSymbolicLink() ? readlinkSync(path) : stat.isFile() ? readFileSync(path) : "";
      held = `${stat.mode.toString(8)} ${createHash("sha256").update(bytes).digest("hex")}`;
    }
    changes.set(name, held);
  }
  return changes;
}

/**
 * Refuse a verdict whose probes or checks moved HEAD or branch (MRB-350) or changed a tracked file
 * (MRB-372). Read before the first probe, after each command probe and check, and after the last
 * one, a change means the passes belong to no single state of the tree. This sees a change that is
 * still there at a read, not one made and undone between two reads.
 */
export function identityDrift(entry: RepoIdentity, final: RepoIdentity): string[] {
  if (entry[0] === final[0] && entry[1] === final[1]) {
    const names = [...new Set([...entry[2].keys(), ...final[2].keys()])].filter((n) => entry[2].get(n) !== final[2].get(n)).sort();
    if (!names.length) return [];
    const more = names.length > 5 ? ` and ${names.length - 5} more` : "";
    return [
      `tracked files changed during validation: ${names.slice(0, 5).join(", ")}${more}. A probe or check changed them, ` +
        "so no verdict binds to one state of the tree.",
    ];
  }
  return [
    `repository moved during validation: HEAD ${entry[0]} -> ${final[0]}, branch ${JSON.stringify(entry[1])} -> ` +
      `${JSON.stringify(final[1])}. A probe or check changed it, so no verdict binds to one revision.`,
  ];
}

/** Run a trusted command line, with `args` as `$1` and on. A bare `bash` may resolve to WSL on Windows. */
export function shell(exec: Exec, cwd: string, command: string, ...args: string[]): Promise<ExecResult> {
  return execTimed(exec, exec.shell ?? "sh", ["-c", command, ...(args.length ? ["sh", ...args] : [])], cwd, CHECK_TIMEOUT_MS);
}

/** True when `rel`, a slash-form `relative()` result, names a path strictly inside its base. */
export function isInsideRelative(rel: string): boolean {
  return rel !== "" && rel !== ".." && !rel.startsWith("../") && !isAbsolute(rel);
}

/**
 * `git status --porcelain`, excluding the packet directory (and the branch store's worktree): a
 * packet written into the tree after the snapshot must not make itself stale. The text is
 * whitespace-trimmed when compared, so a packet from validate_packet.py (which strips its stdout)
 * compares equal.
 */
export async function statusPorcelain(exec: Exec, repoRoot: string, packetDir?: string | readonly string[]): Promise<string> {
  const args = ["status", "--porcelain"];
  const excludes: string[] = [];
  for (const dir of typeof packetDir === "string" ? [packetDir] : packetDir ?? []) {
    const rel = relative(repoRoot, resolve(repoRoot, dir)).split(sep).join("/");
    if (isInsideRelative(rel)) excludes.push(`:(exclude)${rel}`);
  }
  if (excludes.length) args.push("--", ".", ...excludes);
  const result = await exec("git", args, { cwd: repoRoot });
  if (result.code !== 0) throw new Error(result.stderr.trim() || "git status failed");
  return result.stdout.trimEnd();
}

export interface RepositoryResult {
  errors: string[];
  notes: string[];
}

export async function validateRepository(args: {
  data: Manifest;
  repoRoot: string;
  exec: Exec;
  /** Commands the repository owner authorised (receiverChecks + trustedProbeCommands). */
  allowedCommands?: readonly string[];
  /** Packet directory (or directories), excluded from the status comparison. */
  packetDir?: string | readonly string[];
  /** Absent means "exact". The caller passes "ancestor" in receive mode only. */
  headPolicy?: HeadPolicy;
  /** Consulted by the ancestor policy only. */
  squashMerged?: SquashMergeProbe;
  /** Probing stops at the first command probe that ends away from it (MRB-350, MRB-372). */
  entryIdentity?: RepoIdentity;
}): Promise<RepositoryResult> {
  const { data, repoRoot, exec } = args;
  const allowed = new Set(args.allowedCommands ?? []);
  const errors: string[] = [];
  const notes: string[] = [];
  const currentHead = await git(exec, repoRoot, "rev-parse", "HEAD");
  const currentBranch = await git(exec, repoRoot, "branch", "--show-current");
  const expected = isRecord(data.repository) ? data.repository : {};
  const ancestor = args.headPolicy === "ancestor";
  const headMoved = expected.head !== currentHead;
  if (headMoved && !ancestor) errors.push(`stale HEAD: packet=${expected.head} current=${currentHead}`);
  if (headMoved && ancestor) {
    const moved = await checkMovedHead({
      packetHead: String(expected.head ?? ""),
      packetBranch: typeof expected.branch === "string" ? expected.branch : "",
      currentHead,
      repoRoot,
      exec,
      squashMerged: args.squashMerged ?? (async () => ({ unavailable: "no squash-merge probe supplied" })),
    });
    errors.push(...moved.errors);
    notes.push(...moved.notes);
  }
  if (expected.branch !== currentBranch) {
    // Ancestor mode judges lineage by the HEAD routes above, so a branch change alone is a note.
    if (ancestor) notes.push(`branch changed: packet=${expected.branch} current=${currentBranch}`);
    else errors.push(`branch drift: packet=${expected.branch} current=${currentBranch}`);
  }
  if (ancestor && headMoved) {
    notes.push("status_porcelain not compared: HEAD moved since the packet, so its recorded tree no longer applies");
  } else {
    const recorded = String(expected.status_porcelain ?? "").trim();
    const status = (await statusPorcelain(exec, repoRoot, args.packetDir)).trim();
    if (recorded !== status) errors.push(`status drift: packet='${recorded}' current='${status}'`);
    else if (status && !headMoved) {
      const tree = await compareTree({
        recorded: expected.tree_digest, present: "tree_digest" in expected, createdAt: data.created_at,
        exec, repoRoot, excludes: typeof args.packetDir === "string" ? [args.packetDir] : args.packetDir ?? [],
      });
      errors.push(...tree.errors);
      notes.push(...tree.notes);
    }
  }
  for (const raw of Array.isArray(data.claims) ? data.claims : []) {
    const claim = verifiedClaim(raw);
    if (!claim) continue;
    if (claim.kind === "command" && !allowed.has(claim.value)) {
      // A command supplied only by the packet is never executed. An unexecuted probe cannot
      // support "verified", so the claim is rejected rather than passed on an advisory note.
      errors.push(
        `claim ${claim.id} command probe is absent from the trusted config allowlist, ` +
          `so a verified status is unsupported: ${claim.value}`,
      );
      continue;
    }
    const failure = await probeFailure(claim, repoRoot, exec);
    if (failure) errors.push(failure);
    if (claim.kind !== "command") continue;
    if (!failure) notes.push(`claim ${claim.id} command probe passed: ${claim.value}`);
    if (args.entryIdentity && identityDrift(args.entryIdentity, await repoIdentity(exec, repoRoot)).length) {
      // A later probe or check could put it back and hide the change.
      errors.push(`claim ${claim.id} command probe moved HEAD or branch, or changed a tracked file; no later probe or check runs: ${claim.value}`);
      break;
    }
  }
  return { errors, notes };
}

interface VerifiedClaim {
  id: unknown;
  kind: unknown;
  value: string;
}

/** The claim's probe when the packet says it is verified. */
function verifiedClaim(raw: unknown): VerifiedClaim | undefined {
  if (!isRecord(raw) || raw.status !== "verified") return undefined;
  const probe = isRecord(raw.probe) ? raw.probe : {};
  return { id: raw.id, kind: probe.kind, value: String(probe.value) };
}

/** Why a path probe fails, or `undefined`: a file or folder must exist there, strictly inside the repository, links followed. Nothing outside is looked up. */
function pathFailure(repoRoot: string, value: string): string | undefined {
  let found;
  try {
    found = followInside(repoRoot, value);
  } catch (e) {
    return `${value} (${(e as NodeJS.ErrnoException).code ?? "it cannot be read"})`;
  }
  if (!found || found.path === realpathSync.native(repoRoot)) return `${value} (it is not inside the repository)`;
  if (!found.exists) return value;
  // Windows answers for a device name such as `NUL` in every folder.
  const stat = statSync(found.path, { throwIfNoEntry: false });
  return stat?.isFile() || stat?.isDirectory() ? undefined : `${value} (it is not a file or a folder)`;
}

/** A commit's own id, whole or shortened to 7 or more characters. A name such as `HEAD` moves to other commits. */
const COMMIT_ID = /^[0-9a-f]{7,64}$/i;

/** Run one claim's probe: why it failed, or `undefined`. The caller has checked that a command is allowed. */
async function probeFailure(claim: VerifiedClaim, repoRoot: string, exec: Exec): Promise<string | undefined> {
  const { id, kind, value } = claim;
  if (kind === "path") {
    const failed = pathFailure(repoRoot, value);
    return failed === undefined ? undefined : `claim ${id} path probe failed: ${failed}`;
  }
  if (kind === "commit") {
    const failed = `claim ${id} commit probe failed: ${value} (it must be the id of a commit in the repository, 7 or more hex characters)`;
    if (!COMMIT_ID.test(value)) return failed;
    const result = await exec("git", ["rev-parse", "--verify", "--quiet", `${value}^{commit}`], { cwd: repoRoot });
    // A branch or tag can be named like an id, and it then resolves to some other commit.
    return result.code === 0 && result.stdout.trim().startsWith(value.toLowerCase()) ? undefined : failed;
  }
  if (kind === "command") {
    const result = await shell(exec, repoRoot, value);
    return result.code === 0 ? undefined : `claim ${id} command probe failed (exit ${result.code}): ${value}`;
  }
  return undefined;
}

/**
 * Probe the verified claims again once every command has run (MRB-372). A receiver check or a
 * later probe can undo what a claim says in a file git does not track, and leave HEAD, branch and
 * every tracked file as they were. A command probe runs again only when another command ran after
 * it; path and commit probes come last, so no command runs after them.
 */
export async function reverifyClaims(args: { data: Manifest; repoRoot: string; exec: Exec; checksRan: boolean }): Promise<string[]> {
  const claims = (Array.isArray(args.data.claims) ? args.data.claims : []).map(verifiedClaim).filter((c) => c !== undefined);
  const commands = claims.filter((c) => c.kind === "command");
  const again = [...(args.checksRan ? commands : commands.slice(0, -1)), ...claims.filter((c) => c.kind !== "command")];
  const errors: string[] = [];
  for (const claim of again) {
    const failure = await probeFailure(claim, args.repoRoot, args.exec);
    if (failure) errors.push(`${failure}. It held before the other probes and checks ran, so one of them undid it.`);
  }
  return errors;
}

/**
 * Produce mode: refuse a packet whose HEAD is not the session-close commit. The close commits
 * first and only then may the packet record HEAD; reversed, the close moves HEAD out from under
 * the packet and the next session rejects it as stale. Opt-in; `contains` is a literal substring.
 */
export async function validateCloseCommit(args: {
  closeCommit: { contains: string } | undefined;
  repoRoot: string;
  exec: Exec;
}): Promise<string[]> {
  const marker = args.closeCommit?.contains;
  if (!marker) return [];
  const message = await git(args.exec, args.repoRoot, "log", "-1", "--pretty=%B");
  if (message.includes(marker)) return [];
  return [
    `HEAD is not the close commit: its message does not carry ${JSON.stringify(marker)}. ` +
      "Close first, then produce the packet -- a packet made before the close records a HEAD the close then moves.",
  ];
}

/** Whether `name` is a packet's file name: `<UTC stamp>-<id8>.md`. A README kept beside the packets is not. */
export const isPacketName = (name: string): boolean => /^\d{8}T\d{6}Z-.+\.md$/.test(name);

/** Bytes a packet may hold. Real ones are a few kilobytes. */
export const PACKET_LIMIT = 4 * 1024 * 1024;

/**
 * Whether a packet's name carries a time that has come, with a day to spare for another machine's
 * clock. A name dated later would stay the newest packet for good.
 */
export function isDue(name: string): boolean {
  const at = Date.parse(name.replace(/^(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)(\d\d)Z.*$/s, "$1-$2-$3T$4:$5:$6Z"));
  return at <= Date.now() + 86_400_000;
}

/**
 * The packets among `entries`, newest first by name (names start with a UTC timestamp). A link, a
 * pipe or a folder is not one. A packet left out is named in `notes`.
 */
export function packetNames(entries: readonly { name: string; file: boolean }[], notes: string[]): string[] {
  const named = entries.filter(({ name }) => isPacketName(name));
  const names = named.filter(({ name, file }) => file && isDue(name)).map(({ name }) => name).sort().reverse();
  const left = named.filter(({ name }) => !names.includes(name)).map(({ name }) => asData(name, 80));
  if (left.length) notes.push(`${left.length} stored packet(s) left out, not a regular file or dated in the future: ${left.slice(0, 3).join(", ")}`);
  return names;
}

/**
 * Why `dir` cannot hold this project's packets, or `undefined`: a folder of the repository that is
 * a link to somewhere outside it, which a cloned repository can carry.
 */
export function leadsOutside(repoRoot: string, dir: string): string | undefined {
  if (!isInsideRelative(relative(repoRoot, dir).split(sep).join("/"))) return undefined; // the config names a folder elsewhere
  if (followInside(repoRoot, dir)) return undefined;
  return `${dir} leads outside the repository through a link. Remove the link, or name the folder it leads to in .pi/engineering-env.json under sessionPacket`;
}

/** One stored packet: a file in the packet directory, or a file on the branch store. */
export interface StoredPacket {
  /** File name, `<UTC stamp>-<id8>.md`; the newest-first order is by name. */
  name: string;
  /** Where it was read from: an absolute path, or `<ref>:<name>`. */
  source: string;
  read: () => Promise<string>;
}

/** Packets in `dir`, newest first, as stored packets. */
export function dirPackets(repoRoot: string, dir: string, notes: string[] = []): StoredPacket[] {
  const outside = leadsOutside(repoRoot, dir);
  if (outside) throw new Error(outside);
  if (!existsSync(dir) || !statSync(dir).isDirectory()) return [];
  const entries = readdirSync(dir, { withFileTypes: true }).map((entry) => ({ name: entry.name, file: entry.isFile() }));
  return packetNames(entries, notes).map((name) => {
    const path = join(dir, name);
    return { name, source: path, read: async () => readRegularFile(path, PACKET_LIMIT) };
  });
}

/**
 * Produce mode: refuse a HEAD the most recent prior packet already claimed -- this session has
 * not closed yet. Walks newest-first to the first file that parses and records a head, so a stray
 * file cannot disable the guard. The packet under validation is not its own prior. With no usable
 * prior (a fresh clone) the check passes.
 */
export async function validateUnclaimedHead(args: {
  repoRoot: string;
  packetDir: string;
  packetPath: string;
  exec: Exec;
}): Promise<string[]> {
  const own = resolve(args.packetPath);
  const priors = dirPackets(args.repoRoot, resolve(args.repoRoot, args.packetDir)).filter((p) => resolve(p.source) !== own);
  return unclaimedHeadErrors({ priors, repoRoot: args.repoRoot, exec: args.exec });
}

/** The unclaimed-HEAD walk over priors from any store, newest first. */
export async function unclaimedHeadErrors(args: { priors: readonly StoredPacket[]; repoRoot: string; exec: Exec }): Promise<string[]> {
  if (args.priors.length === 0) return [];
  const currentHead = await git(args.exec, args.repoRoot, "rev-parse", "HEAD");
  for (const prior of args.priors) {
    let claimed: unknown;
    try {
      const repository = extract(await prior.read()).repository;
      claimed = isRecord(repository) ? repository.head : undefined;
    } catch {
      continue;
    }
    if (!claimed) continue;
    if (claimed !== currentHead) return [];
    return [
      `HEAD ${currentHead} is already claimed by prior packet ${prior.name}: this session has not closed yet. ` +
        "Close first, then produce -- the close moves HEAD, and a packet made before it records a HEAD the receiver will reject as stale.",
    ];
  }
  return [];
}
