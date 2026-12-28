/**
 * Receive-mode probes for `parked[]`: work the packet says was set aside (a branch, a remote
 * branch, a stash, a worktree) must still exist. The structure rules live in packet.ts.
 */
import { existsSync, realpathSync } from "node:fs";
import { join, resolve } from "node:path";
import { remoteBranch } from "./head";
import type { Manifest } from "./packet";
import { type Exec, isBranchName } from "./repo";

function record(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : {};
}

/** A path as text to compare, without looking it up: a packet can name a network folder. */
const comparable = (path: string): string => (process.platform === "win32" ? resolve(path).toLowerCase() : resolve(path));

/** The worktrees git lists, by their real paths. */
async function worktreePaths(exec: Exec, repoRoot: string): Promise<string[]> {
  const result = await exec("git", ["worktree", "list", "--porcelain"], { cwd: repoRoot });
  if (result.code !== 0) return [];
  return result.stdout
    .split(/\r?\n/)
    .filter((line) => line.startsWith("worktree "))
    .map((line) => comparable(line.slice("worktree ".length)));
}

/** `origin: false` leaves origin alone: a project that declares no config was not asked about. */
export async function verifyParked(args: { data: Manifest; repoRoot: string; exec: Exec; origin?: boolean }): Promise<{ errors: string[]; notes: string[] }> {
  const { repoRoot, exec } = args;
  const errors: string[] = [];
  const notes: string[] = [];
  const entries = Array.isArray(args.data.parked) ? args.data.parked : [];
  for (const [i, raw] of entries.entries()) {
    const entry = record(raw);
    const kind = String(entry.kind);
    const ref = String(entry.ref);
    const fail = () => errors.push(`parked[${i}] ${kind} probe failed: ${ref} (${String(entry.reason)})`);
    if ((kind === "branch-exists" || kind === "remote-branch-exists") && !(await isBranchName(exec, repoRoot, ref))) {
      // A glob would match whatever branch happens to exist; the probe names one branch exactly.
      errors.push(`parked[${i}] ${kind} ref ${JSON.stringify(ref)} is not a valid branch name (${String(entry.reason)})`);
    } else if (kind === "branch-exists") {
      const result = await exec("git", ["show-ref", "--verify", "--quiet", `refs/heads/${ref}`], { cwd: repoRoot });
      if (result.code !== 0) fail();
    } else if (kind === "remote-branch-exists" && args.origin === false) {
      notes.push(`parked[${i}] remote-branch-exists not verified: the project has no sessionPacket config, so origin was not contacted`);
    } else if (kind === "remote-branch-exists") {
      const remote = await remoteBranch(exec, repoRoot, ref);
      if (remote === "absent") fail();
      else if (remote !== "present") notes.push(`parked[${i}] remote-branch-exists not verified: could not reach origin: ${remote.unreachable}`);
    } else if (kind === "stash-exists") {
      const result = await exec("git", ["stash", "list", "--format=%H"], { cwd: repoRoot });
      const shas = result.code === 0 ? result.stdout.split(/\r?\n/).filter(Boolean) : [];
      if (!shas.some((sha) => sha.toLowerCase().startsWith(ref.toLowerCase()))) fail();
    } else if (kind === "worktree-exists") {
      // Git keeps listing a worktree whose folder was deleted, until it is pruned.
      const path = resolve(realpathSync.native(repoRoot), ref);
      if (!(await worktreePaths(exec, repoRoot)).includes(comparable(path)) || !existsSync(join(path, ".git"))) fail();
    }
  }
  return { errors, notes };
}
