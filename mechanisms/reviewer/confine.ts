import { realpathSync } from "node:fs";
import { homedir } from "node:os";
import { followInside } from "../shared/inside";

/**
 * Where a path argument of Pi's file tools leads inside `root`, or `undefined` when it leaves it.
 * Pi 1.7.0 drops a leading `@` and turns Unicode spaces into spaces before it opens a path; Pi
 * 1.12.0 opens the path as written first. Both readings must stay inside. Nothing outside `root`
 * is looked up to decide.
 */
export function placeInside(root: string, p: string): { path: string; exists: boolean } | undefined {
  let place;
  for (const spelling of new Set([p.replace(/[\u00A0\u2000-\u200A\u202F\u205F\u3000]/g, " ").replace(/^@/, ""), p])) {
    if (/^file:/i.test(spelling)) return undefined; // Pi opens a file: URL as the path it names
    const at = followInside(root, /^~(?=$|[\\/])/.test(spelling) ? homedir() + spelling.slice(1) : spelling);
    if (!at) return undefined;
    if (!place?.exists) place = at;
  }
  return place;
}

/** Whether a tool may open `p`: the reviewer's tools refuse any other path, so the copy is all the reviewer sees. */
export function insideRoot(root: string, p: string): boolean {
  try {
    return placeInside(root, p) !== undefined;
  } catch {
    return false; // a path that cannot be looked up is not opened
  }
}

/** The files in `claimed` that are not among `opened`, both as path arguments below `root`. */
export function notOpened(root: string, claimed: readonly string[], opened: Iterable<string>): string[] {
  const place = (p: string): string => {
    try {
      const at = placeInside(root, p.replace(/:\d+(?:-\d+)?$/, ""));
      return at?.exists ? realpathSync.native(at.path) : p;
    } catch {
      return p;
    }
  };
  const seen = new Set([...opened].map(place));
  return claimed.filter((p) => !seen.has(place(p)));
}
