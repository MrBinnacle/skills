import { accessSync, constants, existsSync, statSync } from "node:fs";
import { devNull } from "node:os";
import { join, posix, resolve, win32 } from "node:path";
import { followInside } from "./inside";

/** What Pi's `exec` returns, as far as these mechanisms read it. */
export interface RunResult {
  code: number;
  stdout: string;
  stderr: string;
  killed?: boolean;
}

/** Whether `file` is a program that can be started. */
function isProgram(file: string): boolean {
  try {
    if (!statSync(file).isFile()) return false;
    accessSync(file, constants.X_OK);
    return true;
  } catch {
    return false;
  }
}

/**
 * The full path of the program `name`, or `undefined`. Only absolute folders on PATH count.
 * Windows otherwise looks in the folder a program starts in before PATH, so a `git.exe` that a
 * cloned repository carries would run in place of Git. An empty or relative PATH entry does the
 * same everywhere.
 */
export function findProgram(
  name: string,
  env: NodeJS.ProcessEnv = process.env,
  windows = process.platform === "win32",
  exists: (file: string) => boolean = isProgram,
): string | undefined {
  const path = windows ? win32 : posix;
  const list = Object.entries(env).find(([key]) => (windows ? key.toUpperCase() === "PATH" : key === "PATH"))?.[1] ?? "";
  // Without a shell only .com and .exe start on Windows, so a .cmd found here would fail anyway.
  const files = windows && !/\.(?:com|exe)$/i.test(name) ? [`${name}.com`, `${name}.exe`] : [name];
  for (const entry of list.split(path.delimiter)) {
    const folder = windows ? entry.replace(/^"(.*)"$/, "$1") : entry;
    // On Windows `\tools` has no drive and means the drive of the folder Pi runs in.
    if (!path.isAbsolute(folder) || (windows && !/^(?:[A-Za-z]:[\\/]|[\\/]{2})/.test(folder))) continue;
    const found = files.map((file) => path.join(folder, file)).find(exists);
    if (found) return found;
  }
  return undefined;
}

/**
 * Options for every git call: no file-system monitor, hook file, signature check or housekeeping
 * named by the repository's own settings starts, a repository hidden in an ordinary folder is not
 * opened, no remote names a program as its address, and nothing is written to the index as a side
 * effect. A hook written in the settings themselves needs `withoutFilters` as well.
 */
export const QUIET_GIT: readonly string[] = [
  "--no-optional-locks", "-c", "core.fsmonitor=false", "-c", `core.hooksPath=${devNull}`, "-c", "safe.bareRepository=explicit",
  "-c", "log.showSignature=false", "-c", "protocol.ext.allow=never", "-c", "maintenance.auto=false",
];

/**
 * Options for a git call that needs no network. In a partial clone git fetches a missing object
 * by itself, through programs the repository's settings can name. `git fetch` stops at a
 * fetch.parallel that is no number. Older git fetches without that command, so each protocol is
 * off as well: a protocol's own setting wins over protocol.allow.
 */
export const NO_FETCH: readonly string[] = [
  "fetch.parallel=not-allowed-here", "protocol.allow=never",
  ...["file", "git", "ssh", "http", "https"].map((name) => `protocol.${name}.allow=never`),
].flatMap((setting) => ["-c", setting]);

/** Git commands that pass no file through a filter program, and write no branch or index that a hook could watch. */
const PLAIN = new Set(["check-attr", "check-ref-format", "config", "for-each-ref", "log", "ls-files", "ls-remote", "ls-tree", "merge-base", "rev-list", "rev-parse", "show", "show-ref"]);
/** Git commands that run `git status` in every submodule, under the submodule's own settings. */
const IN_SUBMODULES = new Set(["add", "checkout", "commit", "diff", "rebase", "reset", "restore", "status"]);
const NETWORK = new Set(["clone", "fetch", "ls-remote", "pull", "push"]);
const SIGNING = new Set(["am", "cherry-pick", "commit", "merge", "pull", "push", "rebase", "revert", "tag"]);
/** Options that go right after the command: no program shows a diff, and no submodule is fetched or pushed. */
const OWN_OPTIONS: Readonly<Record<string, readonly string[]>> = {
  diff: ["--no-ext-diff", "--no-textconv"], log: ["--no-ext-diff", "--no-textconv"], show: ["--no-ext-diff", "--no-textconv"],
  fetch: ["--no-recurse-submodules"], pull: ["--no-recurse-submodules"], push: ["--no-recurse-submodules"],
};

/** Where the git subcommand stands in `args`, past the options that come before it, or -1. */
function commandAt(args: readonly string[]): number {
  for (let i = 0; i < args.length; i++) {
    if (args[i] === "-c" || args[i] === "-C") i++;
    else if (!args[i].startsWith("-")) return i;
  }
  return -1;
}

/** The git subcommand in `args`, past the options that come before it. */
export function gitCommand(args: readonly string[]): string | undefined {
  return args[commandAt(args)];
}

/** The settings in the output of `git config --null --show-scope --get-regexp`. */
function settings(list: string): { own: boolean; key: string; value: string }[] {
  const fields = list.split("\0");
  const found = [];
  for (let i = 0; i + 1 < fields.length; i += 2) {
    const [key, ...value] = fields[i + 1].split("\n");
    found.push({ own: fields[i] === "local" || fields[i] === "worktree", key, value: value.join("\n") });
  }
  return found;
}

/** Options that switch off every hook that `all` names, the person's own too, as core.hooksPath does for hook files. Git 2.54 and later run them. */
function withoutHooks(all: readonly { key: string }[]): string[] {
  const names = new Set(all.flatMap(({ key }) => /^hook\.([^]*)\.[^.]*$/.exec(key)?.[1] ?? []));
  return [...names].flatMap((name) => {
    if (/[=\r\n]/.test(name)) throw new Error(`the git settings name a hook ${JSON.stringify(name)} that cannot be switched off`);
    return ["-c", `hook.${name}.enabled=false`];
  });
}

/**
 * Options that switch off every hook in the settings, and every filter program named in the
 * repository's own, read from the output of `FILTER_LIST`. A filter from the person's own settings, such as Git LFS, stays, and
 * wins over the repository's filter of that name. It goes too when the repository names an LFS
 * extension, a program that LFS itself would start.
 * Throws on a name that `-c` cannot carry, because git would then run the program after all.
 */
export const FILTER_LIST: readonly string[] = ["config", "--null", "--show-scope", "--get-regexp", "^(filter|hook|lfs\\.extension)\\."];
export function withoutFilters(list: string): string[] {
  const all = settings(list);
  const extended = all.some(({ own, key }) => own && key.startsWith("lfs."));
  const names = new Set<string>();
  const kept = new Map<string, string>();
  for (const { own, key, value } of all) {
    const name = /^filter\.([^]*)\.[^.]*$/.exec(key)?.[1];
    if (name === undefined) continue;
    if (own || extended) names.add(name);
    if (!own && !extended) kept.set(key, value);
  }
  const off = withoutHooks(all);
  for (const name of names) {
    if (/[=\r\n]/.test(name)) throw new Error(`the repository's git settings name a filter ${JSON.stringify(name)} that cannot be switched off`);
    for (const [key, none] of [["clean", ""], ["smudge", ""], ["process", ""], ["required", "false"]]) {
      off.push("-c", `filter.${name}.${key}=${kept.get(`filter.${name}.${key}`) ?? none}`);
    }
  }
  return off;
}

/** Settings that name a program git starts to reach a remote, and to sign. */
const REMOTE_PROGRAM = /^(?:credential\.(?:[^]*\.)?helper|core\.(?:sshcommand|gitproxy|askpass|alternaterefscommand)|remote\.[^]*\.(?:uploadpack|receivepack|vcs)|alias\.remote-[^]*)$/i;
const SIGN_PROGRAM = /^gpg\.(?:[^]*\.)?(?:program|defaultkeycommand)$/i;
const PROGRAM_LIST: readonly string[] = ["config", "--null", "--show-scope", "--get-regexp", "^(credential|core|remote|alias|gpg)\\."];

/** The output of a git call; a failed one is thrown as its result. */
type Lister = (args: readonly string[], cwd: string) => Promise<string>;

/** The `FILTER_LIST` output of every submodule below `cwd` that is present, at any depth. */
async function submoduleFilters(list: Lister, before: readonly string[], cwd: string, seen = new Set<string>()): Promise<string> {
  const index = await list([...before, "ls-files", "-s", "-z", "--full-name", ":/"], cwd);
  const paths = index.split("\0").filter((entry) => entry.startsWith("160000 ")).map((entry) => entry.slice(entry.indexOf("\t") + 1));
  if (paths.length === 0) return "";
  const top = (await list([...before, "rev-parse", "--show-toplevel"], cwd)).replace(/\r?\n$/, "");
  let found = "";
  for (const path of new Set(paths)) {
    const folder = followInside(top, path)?.path;
    // Git would open it, and its settings could not be read here.
    if (folder === undefined || path.includes("\ufffd")) throw new Error(`the submodule ${JSON.stringify(path)} cannot be checked: it leads outside the repository, or its name is not readable text`);
    if (seen.has(folder) || !existsSync(join(folder, ".git"))) continue;
    seen.add(folder);
    found += (await list(FILTER_LIST, folder)) + (await submoduleFilters(list, [], folder, seen));
  }
  return found;
}

/** The folder that a remote's address names, or `undefined` for an address that git reaches another way. */
function remoteFolder(url: string, windows = process.platform === "win32"): string | undefined {
  if (/^file:\/\//i.test(url)) {
    const path = decodeURIComponent(url.slice("file://".length));
    if (windows) return path.replace(/^\/(?=[A-Za-z]:)/, "").replace(/^(?![\\/]|[A-Za-z]:)/, "//");
    return path.startsWith("/") ? path : `//${path}`;
  }
  // As git reads it: with a colon before the first slash it is a host, or a drive on Windows.
  return /^[^/]*:/.test(url) && !(windows && /^[A-Za-z]:/.test(url)) ? undefined : url;
}

/**
 * The option that keeps a remote in a folder from starting programs. Git runs a second git there,
 * under that folder's own hooks and settings and none of the options given here.
 */
async function quietFolder(list: Lister, before: readonly string[], cwd: string, name: string, remote: string | undefined): Promise<string[]> {
  if (remote === undefined) throw new Error(`git ${name} was not started: it names no remote`);
  const push = name === "push";
  const urls = (await list([...before, ...(push ? ["remote", "get-url", "--push", "--all", remote] : ["ls-remote", "--get-url", remote])], cwd)).split(/\r?\n/).filter(Boolean);
  const folders = (urls.length ? urls : [remote]).map((url) => remoteFolder(url));
  if (folders.every((folder) => folder === undefined)) return [];
  if (folders.includes(undefined)) throw new Error(`git ${name} was not started: the remote ${JSON.stringify(remote)} has the address of a folder and of a server. Give each its own remote`);
  const top = (await list([...before, "rev-parse", "--show-toplevel"], cwd)).replace(/\r?\n$/, "") || cwd;
  let hooks = "";
  for (const folder of folders as string[]) {
    if (folder.startsWith("~")) throw new Error(`git ${name} was not started: write the full path of the remote folder ${JSON.stringify(folder)}`);
    const path = resolve(top, folder);
    // The places where git looks for the repository.
    for (const at of [join(path, ".git"), path, join(`${path}.git`, ".git"), `${path}.git`].filter((at) => existsSync(at))) hooks += await list([`--git-dir=${at}`, ...FILTER_LIST], cwd);
  }
  const options = [
    ...QUIET_GIT, ...NO_FETCH, "-c", "core.alternateRefsCommand=: ", "-c", "receive.autogc=false", "-c", "receive.denyCurrentBranch=refuse", ...withoutHooks(settings(hooks)),
  ].map((option) => `'${option.replaceAll("'", "'\\''")}'`).join(" ");
  return [push ? `--receive-pack=git ${options} receive-pack` : `--upload-pack=git ${options} upload-pack`];
}

/**
 * `exec` with every program found by `findProgram`, and every git call
 * made without the programs a repository can name in its settings. Pass it a program's bare name.
 */
export function safeExec<Options extends { cwd: string }>(
  exec: (command: string, args: string[], options: Options) => Promise<RunResult>,
): (command: string, args: string[], options: Options) => Promise<RunResult> {
  return async (command, args, options) => {
    if (/[\\/]/.test(command)) return exec(command, args, options);
    const file = findProgram(command);
    if (!file) return { code: 127, stdout: "", stderr: `${command} was not found in any absolute folder on PATH` };
    if (command !== "git") return exec(file, args, options);
    const at = commandAt(args);
    if (at < 0) return exec(file, [...QUIET_GIT, ...args], options);
    const name = args[at];
    const before = args.slice(0, at);
    const quiet = [...QUIET_GIT, ...(NETWORK.has(name) ? [] : NO_FETCH)];
    const list: Lister = async (query, cwd) => {
      const listed = await exec(file, [...QUIET_GIT, ...NO_FETCH, ...query], { ...options, cwd });
      // 1: there is no such setting. 2: no such remote. 128: this is not a repository, and the real call says so.
      if (listed.killed || ![0, 1, 2, 128].includes(listed.code)) throw listed;
      return listed.code === 0 ? listed.stdout : "";
    };
    let filters: string[] = [];
    let far: string[] = [];
    try {
      if (NETWORK.has(name) || SIGNING.has(name)) {
        const replaced = before.map((arg) => /^core\.(?:sshcommand|askpass)(?==)/i.exec(arg)?.[0].toLowerCase());
        const programs = settings(await list([...before, ...PROGRAM_LIST], options.cwd));
        const named = programs.find(({ own, key, value }) =>
          own && value !== "" && !replaced.includes(key) && ((NETWORK.has(name) && REMOTE_PROGRAM.test(key)) || (SIGNING.has(name) && SIGN_PROGRAM.test(key))));
        if (named) throw new Error(`the repository's own git settings name a program in ${JSON.stringify(named.key)}, so git ${name} was not started. Remove that setting from the repository, or put it in your own settings with git config --global`);
        const remote = args.slice(at + 1).find((arg) => !arg.startsWith("-"));
        // A program that the person's own settings name for this remote is theirs to run.
        const theirs = programs.some(({ key }) => key === `remote.${remote}.${name === "push" ? "receivepack" : "uploadpack"}`);
        if (NETWORK.has(name) && !theirs) far = await quietFolder(list, before, options.cwd, name, remote);
      }
      if (name === "worktree" && args[at + 1] === "add") {
        const include = settings(await list([...before, "config", "--null", "--show-scope", "--get-regexp", "^includeif\\."], options.cwd)).find(({ own }) => own);
        if (include) throw new Error(`the repository's own git settings read another file under a condition (${JSON.stringify(include.key)}), so what they name in a new worktree cannot be checked. Remove that includeIf from the repository, or put it in your own settings with git config --global`);
      }
      if (!PLAIN.has(name)) {
        const inside = IN_SUBMODULES.has(name) ? await submoduleFilters(list, before, options.cwd) : "";
        filters = withoutFilters((await list([...before, ...FILTER_LIST], options.cwd)) + inside);
      }
    } catch (e) {
      return e instanceof Error ? { code: 1, stdout: "", stderr: e.message } : (e as RunResult);
    }
    return exec(file, [...quiet, ...filters, ...before, name, ...(OWN_OPTIONS[name] ?? []), ...far, ...args.slice(at + 1)], options);
  };
}
