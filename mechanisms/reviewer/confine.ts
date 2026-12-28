import { existsSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, isAbsolute, relative, resolve, sep } from "node:path";

/** The real path of the longest existing prefix of `p`, with the rest appended. */
function real(p: string): string {
  let cur = p;
  let rest = "";
  while (!existsSync(cur)) {
    const parent = dirname(cur);
    if (parent === cur) return p;
    rest = cur.slice(parent.length) + rest;
    cur = parent;
  }
  return realpathSync.native(cur) + rest;
}

/**
 * Whether `p`, resolved the way Pi 1.7.0's file tools resolve a path argument (a leading `@` is
 * dropped, `~` is the home directory, Unicode spaces become spaces), stays under `root` once links
 * are followed. The reviewer's tools refuse any other path, so the copy is all the reviewer sees.
 */
export function insideRoot(root: string, p: string): boolean {
  let q = p.replace(/[\u00A0\u2000-\u200A\u202F\u205F\u3000]/g, " ").replace(/^@/, "");
  if (q === "~" || q.startsWith("~/") || q.startsWith("~\\")) q = homedir() + q.slice(1);
  if (/^file:/i.test(q)) return false; // Pi opens a file: URL as the path it names
  const rel = relative(real(root), real(resolve(root, q)));
  return rel === "" || (rel !== ".." && !rel.startsWith(`..${sep}`) && !isAbsolute(rel));
}
