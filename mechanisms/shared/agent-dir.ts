import { homedir } from "node:os";
import { posix, win32 } from "node:path";
import { fileURLToPath } from "node:url";

/**
 * Pi's own settings folder, read from `PI_CODING_AGENT_DIR` as Pi reads it (Pi 1.12.0): an empty
 * value counts as unset, a leading `~` is the home folder, and a file address or, on Windows, a
 * Git Bash path is converted. `undefined` when the result depends on the folder Pi runs in: a
 * project could then supply the settings.
 */
export function agentDir(
  value = process.env.PI_CODING_AGENT_DIR,
  windows = process.platform === "win32",
  home = homedir(),
): string | undefined {
  const path = windows ? win32 : posix;
  let dir = value || path.join(home, ".pi", "agent");
  if (/^file:\/\//.test(dir)) {
    try {
      dir = fileURLToPath(dir, { windows });
    } catch {
      return undefined;
    }
  }
  if (windows) dir = dir.replace(/^\/(?:mnt\/|cygdrive\/)?([a-z])(?=\/|$)/i, "$1:\\");
  if (dir === "~" || dir.startsWith("~/") || (windows && dir.startsWith("~\\"))) dir = path.join(home, dir.slice(2));
  // On Windows `\x` has no drive and means the drive of the folder Pi runs in.
  return path.isAbsolute(dir) && (!windows || /^(?:[a-z]:|[\\/]{2})/i.test(dir)) ? path.normalize(dir) : undefined;
}
