import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { constants } from "node:fs";
import { open } from "node:fs/promises";
import { resolve } from "node:path";
import { followInside } from "../shared/inside";
import { FILTER_LIST, safeExec, withoutFilters } from "../shared/program";
import { type Commit, createEolGuard, type EolGuard, parseNameStatus } from "./eol";

/** A git call that waits, for example on a FIFO named `.gitattributes`, ends here, so the agent's command returns. */
const TIMEOUT_MS = 60_000;
/** A larger file is not read. */
const MAX_BYTES = 64 * 1024 * 1024;

/**
 * The bytes of a regular file inside `root`, or undefined. Checked and read through one descriptor,
 * opened without waiting, so a FIFO, a device or a link out of the repository is never read.
 */
export async function readInside(root: string, rel: string, max = MAX_BYTES): Promise<Uint8Array | undefined> {
  try {
    const at = followInside(root, rel);
    if (!at?.exists) return undefined;
    const file = await open(at.path, constants.O_RDONLY | (constants.O_NONBLOCK ?? 0));
    try {
      const stat = await file.stat();
      return stat.isFile() && stat.size <= max ? new Uint8Array(await file.readFile()) : undefined;
    } finally {
      await file.close();
    }
  } catch {
    return undefined;
  }
}

function report(ctx: ExtensionContext, message: string): void {
  if (ctx.hasUI) ctx.ui.notify(message, "warning");
  else console.error(message);
}

/**
 * Appends a note to a `write`, `edit`, `bash` or `powershell` result when a tracked file under the
 * session's repository went from one uniform line ending to the other. Reads go through git, which
 * starts no hook, monitor, filter or fetch for them; a session outside a git repository disables the
 * guard and says so once.
 */
export default function (pi: ExtensionAPI) {
  let guard: EolGuard | undefined;
  let newCommits: () => Promise<Commit[]> = async () => [];
  const run = safeExec((command, args, options: { cwd: string }) => pi.exec(command, args, { ...options, timeout: TIMEOUT_MS }));

  pi.on("session_start", async (_event, ctx) => {
    const top = await run("git", ["rev-parse", "--show-toplevel"], { cwd: ctx.cwd });
    if (top.code !== 0) {
      guard = undefined;
      report(ctx, `eol-guard disabled: ${top.code === 127 ? "git was not found in any absolute folder on PATH" : "not inside a git repository"}`);
      return;
    }
    const root = resolve(top.stdout.trim());

    const git = (...args: string[]) => run("git", args, { cwd: root });
    // Every filter is off, the person's own too: Git LFS starts programs that the repository's settings name.
    let off: string[] = [];
    const findFilters = async () => {
      const r = await git(...FILTER_LIST);
      if (r.code > 1) return false; // 1: there is none
      try {
        off = withoutFilters(r.stdout.replace(/(^|\0)(?:system|global|command)(?=\0filter\.)/g, "$1local"));
        return true;
      } catch {
        return false; // a name that cannot be switched off
      }
    };
    /** Whether git stores `path` through a filter, so what it stores cannot be compared here. */
    const isFiltered = async (...paths: string[]) => {
      if (off.length === 0) return false;
      const r = await git("check-attr", "-z", "filter", "--", ...paths);
      return r.stdout.split("\0").some((value, i) => i % 3 === 2 && off.includes(`filter.${value}.clean=`));
    };
    // stdout is decoded text; `\r` survives decoding, which is all the count needs.
    const bytes = (r: { code: number; stdout: string }) => (r.code === 0 ? new TextEncoder().encode(r.stdout) : undefined);
    const changes = async (...revs: string[]) => {
      const r = await git(...off, "diff", "--name-status", "--ignore-submodules=all", "-M", "-z", ...revs, "--");
      return r.code === 0 ? parseNameStatus(r.stdout) : undefined;
    };

    // HEAD's reflog, newest first. It says how HEAD moved, so a checkout, pull or rebase that brings in someone
    // else's endings is not read as this session's conversion; `git commit` writes "commit" or "commit (amend)".
    const moves = async (...limit: string[]) => {
      const r = await git("log", "-g", "--no-show-signature", "--date=raw", "--format=%H%x09%gd%x09%gs", ...limit, "HEAD", "--");
      return r.code === 0 ? r.stdout.split(/\r?\n/).filter(Boolean) : [];
    };
    let seen: string | undefined = (await moves("-1"))[0];
    newCommits = async () => {
      const latest = (await moves("-1"))[0];
      if (latest === seen) return [];
      const all = await moves();
      const since = seen === undefined ? all.length : all.indexOf(seen);
      seen = latest;
      const commits: Commit[] = [];
      for (let i = since - 1; i >= 0; i--) {
        const [to, , how] = all[i]!.split("\t");
        const from = all[i + 1]?.split("\t")[0];
        if (from && /^commit( \(amend\))?:/.test(how ?? "")) commits.push({ from, to: to!, changes: await changes(from, to!) });
      }
      return commits;
    };

    guard = createEolGuard({
      readWorking: (rel) => readInside(root, rel),
      async readHead(rel) {
        // --filters applies the checkout conversion (core.autocrlf, .gitattributes eol), so HEAD is
        // read as the working tree would hold it; `git show` gives the raw blob, which is LF under
        // autocrlf=true and would mark every untouched CRLF checkout as converted.
        return bytes(await git(...off, "cat-file", "--filters", `HEAD:${rel}`));
      },
      // Both sides come from git here, so what it stores is compared, with no checkout conversion.
      readCommitted: async (commit, rel) => bytes(await git("cat-file", "blob", `${commit}:${rel}`)),
      // Before the first commit there is no HEAD, and nothing to compare with.
      changedFiles: async () => !(await findFilters()) ? undefined : (await changes("HEAD")) ?? ((await git("rev-parse", "-q", "--verify", "HEAD")).code === 0 ? undefined : []),
      newCommits: () => newCommits(),
      async gitShowsEndingChange({ path, was }) {
        if (await isFiltered(was, path)) return "filtered";
        const numstat = (...flags: string[]) => git(...off, "--literal-pathspecs", "diff", "--numstat", "--ignore-submodules=all", "-M", ...flags, "HEAD", "--", ...new Set([was, path]));
        const [plain, ignoringCr] = await Promise.all([numstat(), numstat("--ignore-cr-at-eol")]);
        return plain.code !== 0 || ignoringCr.code !== 0 || plain.stdout !== ignoringCr.stdout;
      },
    });
  });

  pi.on("before_agent_start", async () => {
    if (!guard) return;
    guard.runStarted();
    await newCommits(); // commits the person made between runs are theirs
  });

  pi.on("tool_result", async (event) => {
    const note = await guard?.toolFinished(event.toolName, event.input, event.isError);
    if (!note) return undefined;
    return {
      content: [...event.content, { type: "text", text: `\n${note}` }],
      structuredContent: event.structuredContent,
    };
  });
}
