import { closeSync, constants, existsSync, fstatSync, lstatSync, openSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

export const CONFIG_PATH = join(".pi", "engineering-env.json");

/**
 * Regexes (as strings) for shell commands that count as running the project's checks. The gate
 * tests each against every command segment.
 */
export const DEFAULT_CHECK_COMMANDS: readonly string[] = [
  "^(npm|pnpm|yarn|bun)( run)? (test|check|lint|typecheck)\\b",
  "^bun test\\b",
  "^(npx |bunx |npm exec |pnpm (exec )?|yarn (run )?)?(vitest|jest|tsc|eslint|biome)\\b",
  "^(python3? -m |py -m |uv run |uvx |poetry run )?(pytest|unittest|mypy|ruff)\\b",
  "^cargo (test|check|clippy)\\b",
  "^go (test|vet)\\b",
  "^(make|just) (test|check|lint)\\b",
  "^pre-commit run\\b",
];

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
 */
export function readRegularFile(path: string): string {
  const fd = openSync(path, constants.O_RDONLY | (constants.O_NONBLOCK ?? 0));
  try {
    if (!fstatSync(fd).isFile()) throw new Error("not a regular file");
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
 * Pi reports a project trusted, without asking, when it holds nothing Pi gates (Pi 1.5.0).
 * Requiring `.pi/settings.json`, which Pi gates, means the trust covers a decision someone made.
 */
export function loadConfig(projectRoot: string, piTrusted: boolean): ConfigResult {
  const path = join(projectRoot, CONFIG_PATH);
  const defaults = { checkCommands: DEFAULT_CHECK_COMMANDS };
  const entry = inspectPolicy(path);
  if (entry === "absent") return { ok: true, config: defaults };
  if (!existsSync(join(projectRoot, ".pi", "settings.json"))) {
    return { ok: true, config: defaults, ignored: `${CONFIG_PATH} ignored: the project has no .pi/settings.json. These mechanisms need it, because without a file Pi gates, Pi reports the project trusted without asking. Add .pi/settings.json ({} is enough), then trust the project with /trust and restart Pi, or run pi with -a.` };
  }
  if (!piTrusted) {
    return { ok: true, config: defaults, ignored: `${CONFIG_PATH} ignored: Pi does not trust this project. Trust it with /trust and restart Pi, or run pi with -a to trust it for one command.` };
  }
  const fail = (why: string): ConfigResult => ({ ok: false, error: `${CONFIG_PATH}: ${why}` });
  if (entry !== "file") return fail(entry);

  let text: string;
  try {
    text = readRegularFile(path);
  } catch (e) {
    const why = (e as Error).message === "not a regular file" ? "not a regular file" : `cannot be read (${(e as Error).message})`;
    return fail(why);
  }
  let raw: unknown;
  try {
    raw = JSON.parse(text);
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
  return { ok: true, config };
}
