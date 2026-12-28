import { closeSync, constants, existsSync, fstatSync, lstatSync, openSync, readFileSync, realpathSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { agentDir } from "./agent-dir";
import { parseUniqueJson } from "./text";

export const CONFIG_PATH = join(".pi", "engineering-env.json");

/**
 * Regexes (as strings) for shell commands that count as running the project's checks. The gate
 * tests each against every command segment. The name must end there: `make test-fixtures` is not
 * `make test`, while `npm run test:unit` is a test run.
 */
export const DEFAULT_CHECK_COMMANDS: readonly string[] = [
  "^(npm|pnpm|yarn|bun)( run)? (test|check|lint|typecheck)(?![\\w-])",
  "^bun test(?![\\w-])",
  "^(npx |bunx |npm exec |pnpm (exec )?|yarn (run )?)?(vitest|jest|tsc|eslint|biome)(?![\\w-])",
  "^(python3? -m |py -m |uv run |uvx |poetry run )?(pytest|unittest|mypy|ruff)(?![\\w-])",
  "^cargo (test|check|clippy)(?![\\w-])",
  "^go (test|vet)(?![\\w-])",
  "^(make|just) (test|check|lint)(?![\\w-])",
  "^pre-commit run(?![\\w-])",
];

/** Every top-level key of the file. Another key is reported: it may be a misspelled check. */
const KEYS: readonly string[] = ["checkCommands", "checks", "sessionPacket", "reviewer"];

export interface Config {
  checkCommands: readonly string[];
  /**
   * Declared checks, name to exact shell command. When present, the gate credits only an
   * observed run of one of these commands and ignores `checkCommands`.
   */
  checks?: Readonly<Record<string, string>>;
  /** Owned and validated by the session-packet extension. */
  sessionPacket?: Record<string, unknown>;
  /** Owned and validated by the reviewer extension (reviewer/select.ts). */
  reviewer?: unknown;
}

/**
 * Reads `path` only when it is a regular file, checked and read through one descriptor, so a
 * FIFO or device put at the path cannot block the read. O_NONBLOCK is 0 where it does not exist (Windows).
 * A file of more than `max` bytes is refused.
 */
export function readRegularFile(path: string, max = Infinity): string {
  const fd = openSync(path, constants.O_RDONLY | (constants.O_NONBLOCK ?? 0));
  try {
    const stat = fstatSync(fd);
    if (!stat.isFile()) throw new Error("not a regular file");
    if (stat.size > max) throw new Error(`larger than ${max} bytes`);
    return readFileSync(fd, "utf-8");
  } finally {
    closeSync(fd);
  }
}

/**
 * What the config path holds: "absent" (only a definite miss), "file" (a regular file, possibly
 * through a link), or the reason no read should open it: a broken link, a directory, a FIFO or
 * device (opening one can have effects), or a lookup that failed. Checked before any open.
 */
export function inspectPolicy(path: string): "absent" | "file" | string {
  try {
    lstatSync(path);
  } catch (e) {
    const code = (e as NodeJS.ErrnoException).code;
    return code === "ENOENT" || code === "ENOTDIR" ? "absent" : `cannot be inspected (${code ?? (e as Error).message})`;
  }
  try {
    return statSync(path).isFile() ? "file" : "is not a regular file";
  } catch (e) {
    return `is a link whose target cannot be read (${(e as NodeJS.ErrnoException).code ?? (e as Error).message})`;
  }
}

export type ConfigResult = { ok: true; config: Config; ignored?: string } | { ok: false; error: string };

/**
 * The directory whose config applies when Pi starts in `cwd`: the repository root. A root without
 * the file leaves `cwd`'s own file in force.
 */
export function configRoot(cwd: string): string {
  const start = resolve(cwd);
  const has = (dir: string) => inspectPolicy(join(dir, CONFIG_PATH)) !== "absent";
  for (let root = start; ; root = dirname(root)) {
    if (existsSync(join(root, ".git"))) return !has(root) && has(start) ? start : root;
    if (root === dirname(root)) return start;
  }
}

/**
 * Whether Pi has a saved decision to trust `root`: the nearest one at or above it, as Pi reads
 * its own `trust.json` (Pi 1.12.0), else the person's `defaultProjectTrust: "always"`. A file that
 * cannot be read holds no decision, and neither does a settings folder that depends on where Pi runs.
 */
function trustSaved(root: string): boolean {
  const fold = (path: string) => (process.platform === "win32" ? path.toLowerCase() : path);
  const settings = agentDir();
  if (settings === undefined) return false;
  const read = (name: string): Record<string, unknown> => {
    const path = join(settings, name);
    return existsSync(path) ? JSON.parse(readRegularFile(path)) : {};
  };
  try {
    const saved = Object.entries(read("trust.json"));
    for (let at = realpathSync.native(root); ; at = dirname(at)) {
      const here = saved.filter(([path, decision]) => typeof decision === "boolean" && fold(path) === fold(at));
      if (here.length > 0) return here.every(([, decision]) => decision);
      if (at === dirname(at)) return read("settings.json").defaultProjectTrust === "always";
    }
  } catch {
    return false;
  }
}

/** Whether Pi was started with `-a`, which trusts the project for this run and saves nothing. Read as Pi reads it. */
function approvedForThisRun(argv: readonly string[]): boolean {
  const end = argv.indexOf("--");
  const last = (end < 0 ? argv : argv.slice(0, end)).findLast((arg) => ["-a", "--approve", "-na", "--no-approve"].includes(arg));
  return last === "-a" || last === "--approve";
}

/**
 * Whether a config that was not applied in full certainly names no reviewer. A key this file does
 * not know may be a misspelled `reviewer`.
 */
export function namesNoReviewer(raw: unknown): boolean {
  return typeof raw === "object" && raw !== null && !Array.isArray(raw) &&
    Object.keys(raw).every((key) => key !== "reviewer" && KEYS.includes(key));
}

/**
 * The config that applies when Pi starts in `cwd` (see `configRoot`). `ignored` says what was not
 * applied: the whole file, or one key.
 *
 * Pi reports a project trusted, without asking, when it holds nothing Pi gates, and does so once,
 * at its start (Pi 1.7.0 to 1.12.0). A file that a branch switch brings later was never asked
 * about, so the root needs a saved decision, or `pi -a` for this run. `piTrusted` and `-a` speak for
 * `cwd` alone, so a root above it needs the saved one.
 */
export function loadConfig(cwd: string, piTrusted: boolean, argv: readonly string[] = process.argv.slice(2)): ConfigResult {
  const root = configRoot(cwd);
  const below = root !== resolve(cwd);
  const path = join(root, CONFIG_PATH);
  const defaults = { checkCommands: DEFAULT_CHECK_COMMANDS };
  const entry = inspectPolicy(path);
  if (entry === "absent") return { ok: true, config: defaults };
  if (!existsSync(join(root, ".pi", "settings.json"))) {
    return { ok: true, config: defaults, ignored: `${CONFIG_PATH} ignored: the project has no .pi/settings.json. These mechanisms need it, because without a file Pi gates, Pi reports the project trusted without asking. Add .pi/settings.json ({} is enough), then trust the project with /trust and restart Pi, or run pi with -a.` };
  }
  if (below && !trustSaved(root)) {
    return { ok: true, config: defaults, ignored: `${CONFIG_PATH} ignored: Pi runs in a subfolder, and Pi has no saved decision to trust the repository root. Start Pi in ${root}, or trust the project there once with /trust and then restart Pi here.` };
  }
  if (!piTrusted) {
    return { ok: true, config: defaults, ignored: `${CONFIG_PATH} ignored: Pi does not trust this project. Trust it with /trust and restart Pi, or run pi with -a to trust it for one command.` };
  }
  if (!below && !approvedForThisRun(argv) && !trustSaved(root)) {
    return { ok: true, config: defaults, ignored: `${CONFIG_PATH} ignored: Pi has no saved decision to trust this project. Pi can report a project trusted without having asked, and a choice for one session is not saved. Trust it with /trust and restart Pi, or run pi with -a.` };
  }
  const fail = (why: string): ConfigResult => ({ ok: false, error: `${CONFIG_PATH}: ${why}` });
  if (entry !== "file") return fail(entry);

  let text: string;
  try {
    text = readRegularFile(path, 1024 * 1024);
  } catch (e) {
    const why = (e as Error).message === "not a regular file" ? "not a regular file" : `cannot be read (${(e as Error).message})`;
    return fail(why);
  }
  let raw: unknown;
  try {
    raw = parseUniqueJson(text);
  } catch (e) {
    return fail(`not valid JSON (${(e as Error).message})`);
  }
  if (typeof raw !== "object" || raw === null || Array.isArray(raw)) return fail("must be a JSON object");
  const obj = raw as Record<string, unknown>;

  let checkCommands: readonly string[] = DEFAULT_CHECK_COMMANDS;
  if (obj.checkCommands !== undefined) {
    if (!Array.isArray(obj.checkCommands)) return fail("checkCommands must be an array of regex strings");
    for (const [i, pattern] of obj.checkCommands.entries()) {
      if (typeof pattern !== "string") return fail(`checkCommands[${i}] must be a string`);
      try {
        new RegExp(pattern);
      } catch (e) {
        return fail(`checkCommands[${i}] is not a valid regex (${(e as Error).message})`);
      }
    }
    checkCommands = obj.checkCommands as string[];
  }

  const config: Config = { checkCommands };
  if (obj.checks !== undefined) {
    if (obj.checkCommands !== undefined) return fail("declare checks or checkCommands, not both");
    const c = obj.checks;
    if (typeof c !== "object" || c === null || Array.isArray(c)) return fail("checks must be an object of name to command");
    const entries = Object.entries(c);
    if (entries.length === 0) return fail("checks must declare at least one check");
    for (const [name, command] of entries) {
      if (!/^[\w.-]+$/.test(name)) return fail(`checks name ${JSON.stringify(name)} must be letters, digits, '_', '.' or '-'`);
      if (typeof command !== "string" || command.trim() === "") return fail(`checks.${name} must be a non-empty command string`);
    }
    config.checks = c as Record<string, string>;
  }
  if (obj.sessionPacket !== undefined) {
    const sp = obj.sessionPacket;
    if (typeof sp !== "object" || sp === null || Array.isArray(sp)) return fail("sessionPacket must be an object");
    config.sessionPacket = sp as Record<string, unknown>;
  }
  if (obj.reviewer !== undefined) config.reviewer = obj.reviewer;

  const notes = Object.keys(obj).filter((key) => !KEYS.includes(key))
    .map((key) => `${CONFIG_PATH}: unknown key ${JSON.stringify(key)} was not applied; known keys: ${KEYS.join(", ")}. Correct it or remove it.`);
  const second = join(resolve(cwd), CONFIG_PATH);
  if (below && inspectPolicy(second) !== "absent") {
    notes.push(`${second} was not applied: the file at the repository root applies. Move what you need into ${path}, then delete this one.`);
  }
  return notes.length > 0 ? { ok: true, config, ignored: notes.join(" ") } : { ok: true, config };
}
