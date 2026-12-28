/**
 * Detects a uniform line-ending conversion: a tracked file that was LF-only at HEAD and is now
 * CRLF-only, or the reverse. The mixed-endings predicate a typical guard uses (`crlf > 0 &&
 * lf > 0`) is blind to exactly this case, and the case is the one where the diff damage is
 * total (`uniform-eol/guard-design.md`). No Pi imports: file and git reads are injected so the
 * tests run on bytes.
 */

import { asName } from "../shared/name";

export interface EolCount {
  crlf: number;
  lf: number;
}

export type EolKind = "crlf" | "lf" | "mixed" | "none";

export function countEol(bytes: Uint8Array): EolCount {
  let crlf = 0;
  let lf = 0;
  for (let i = 0; i < bytes.length; i++) {
    if (bytes[i] === 0x0a) {
      if (i > 0 && bytes[i - 1] === 0x0d) crlf++;
      else lf++;
    }
  }
  return { crlf, lf };
}

export function kindOf(count: EolCount): EolKind {
  if (count.crlf === 0 && count.lf === 0) return "none";
  if (count.lf === 0) return "crlf";
  if (count.crlf === 0) return "lf";
  return "mixed";
}

/** True when `before` and `after` are each uniform and of opposite kinds. */
export function isUniformConversion(before: EolCount, after: EolCount): boolean {
  const b = kindOf(before);
  const a = kindOf(after);
  return (b === "lf" && a === "crlf") || (b === "crlf" && a === "lf");
}

/** One tracked file that differs between two versions; `was` differs from `path` when it was renamed. */
export interface Change {
  path: string;
  was: string;
}

/** A commit made since the last look, and what it changed. */
export interface Commit {
  from: string;
  to: string;
  /** Undefined when git could not say. */
  changes: Change[] | undefined;
}

/** Reads `git diff --name-status -z` output. Under `-z` git writes every name as it is, with no quoting. */
export function parseNameStatus(out: string): Change[] {
  const fields = out.split("\0");
  const changes: Change[] = [];
  for (let i = 0; i + 1 < fields.length; ) {
    const status = fields[i++]!;
    const was = fields[i++]!;
    changes.push({ was, path: /^[RC]/.test(status) ? fields[i++]! : was });
  }
  return changes;
}

export interface EolGuardDeps {
  /** Bytes of the working file, or undefined when it does not exist. */
  readWorking(relPath: string): Promise<Uint8Array | undefined>;
  /** Bytes of the file at HEAD, or undefined when HEAD does not hold it. */
  readHead(relPath: string): Promise<Uint8Array | undefined>;
  /** Bytes git stores for the file in a commit, or undefined when the commit does not hold it. */
  readCommitted(commit: string, relPath: string): Promise<Uint8Array | undefined>;
  /** Tracked files that differ from HEAD, or undefined when git could not say. */
  changedFiles(): Promise<Change[] | undefined>;
  /** The commits `git commit` made since the last call. */
  newCommits(): Promise<Commit[]>;
  /**
   * False when git's own diff of the file against HEAD would not show the ending change, as under
   * core.autocrlf=true, where git stores LF whatever endings the working file has. "filtered" when
   * git stores the file through a filter program such as Git LFS, which the guard does not run.
   */
  gitShowsEndingChange(change: Change): Promise<boolean | "filtered">;
}

export interface EolGuard {
  runStarted(): void;
  /** A note to append to the tool result, or undefined when nothing was converted. */
  toolFinished(toolName: string, input: Record<string, unknown>, isError: boolean): Promise<string | undefined>;
}

/** Shell-ish tools after which any tracked file may have changed. */
const SHELL_TOOLS: ReadonlySet<string> = new Set(["bash", "powershell"]);
const FILE_TOOLS: ReadonlySet<string> = new Set(["edit", "write"]);
/** Beyond this, a shell command touched too many files for a per-file byte read to stay cheap. */
const MAX_FILES_PER_SHELL_CALL = 200;

export function describe({ path, was }: Change, before: EolCount, after: EolCount, commit?: string): string {
  const label = (c: EolCount) => `${kindOf(c).toUpperCase()}-only (${c.crlf + c.lf} lines)`;
  return [
    `EOL guard: ${asName(path)} was ${label(before)} ${commit ? "before" : "at"} ${commit ? `commit ${commit.slice(0, 7)}` : "HEAD"}${was === path ? "" : ` as ${asName(was)}`} and is now ${label(after)}.`,
    "Every line of it will show as changed. If a script wrote it, the write translated the line endings",
    "(on Windows, Python's text-mode write does this by default): rewrite the file with its original",
    "endings - write bytes, or open with newline='' - before going on. The diffstat is the only other",
    commit ? "place this shows." : "place this shows, and only at commit time.",
  ].join(" ");
}

const DIFFER = "tracked files differ from HEAD";

/** The file name in a tool-call path, folded for a case-insensitive disk. Older Pi versions drop a leading `@`. */
const nameOf = (path: string) => path.slice(Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\")) + 1).replace(/^@/, "").toLowerCase();

export function createEolGuard(deps: EolGuardDeps): EolGuard {
  const reported = new Set<string>();
  const toldUnread = new Set<string>();

  async function check(change: Change, commit?: Commit): Promise<string | undefined> {
    if (reported.has(change.path)) return undefined;
    const [head, now] = await Promise.all(
      commit
        ? [deps.readCommitted(commit.from, change.was), deps.readCommitted(commit.to, change.path)]
        : [deps.readHead(change.was), deps.readWorking(change.path)],
    );
    if (head === undefined || now === undefined) return undefined;
    const before = countEol(head);
    const after = countEol(now);
    if (!isUniformConversion(before, after)) return undefined;
    const shows = commit ? true : await deps.gitShowsEndingChange(change);
    if (!shows) return undefined;
    if (shows === "filtered") {
      if (toldUnread.has(shows)) return undefined;
      toldUnread.add(shows);
      return `EOL guard: ${asName(change.path)} goes through a git filter, such as Git LFS. The guard does not run filters, so it does not check the line endings of files like this one; it checks the others. This note shows once per run.`;
    }
    reported.add(change.path);
    return describe(change, before, after, commit?.to);
  }

  /** The changes to read, or none and the reason why, said once per run. */
  function readable(changes: Change[] | undefined, what: string, look: string): { files: Change[]; why?: string } {
    if (changes && changes.length <= MAX_FILES_PER_SHELL_CALL) return { files: changes };
    if (toldUnread.has(what)) return { files: [] };
    toldUnread.add(what);
    if (!changes) return { files: [], why: `EOL guard: git could not list which ${what}, so line endings were not checked. This note shows once per run.` };
    const why = `EOL guard: ${changes.length} ${what}, more than the ${MAX_FILES_PER_SHELL_CALL} it reads after a shell command, so line endings after shell commands are not checked while that many differ. This note shows once per run. Run \`${look}\` to see whether a command converted them.`;
    return { files: [], why };
  }

  return {
    runStarted() {
      reported.clear();
      toldUnread.clear();
    },
    async toolFinished(toolName, input, isError) {
      const notes: (string | undefined)[] = [];
      if (FILE_TOOLS.has(toolName)) {
        if (isError) return undefined;
        // Matched by file name against git's own list, so no link, home folder or path prefix has to be resolved.
        const name = nameOf(String(input.path));
        const named = (await deps.changedFiles())?.filter((c) => nameOf(c.path) === name);
        const { files, why } = readable(named, DIFFER, "git diff --stat");
        notes.push(why);
        for (const c of files) notes.push(await check(c));
      } else if (SHELL_TOOLS.has(toolName)) {
        // A command that failed may have converted files before it did, so its exit status decides nothing here.
        const { files, why } = readable(await deps.changedFiles(), DIFFER, "git diff --stat");
        notes.push(why);
        for (const c of files) notes.push(await check(c));
        for (const commit of await deps.newCommits()) {
          const made = readable(commit.changes, "files changed in a new commit", "git show --stat");
          notes.push(made.why);
          for (const c of made.files) notes.push(await check(c, commit));
        }
      }
      return notes.filter(Boolean).join("\n") || undefined;
    },
  };
}
