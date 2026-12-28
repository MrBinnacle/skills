import { lstatSync, readlinkSync, realpathSync } from "node:fs";
import { dirname, isAbsolute, join, parse, relative, resolve, sep, win32 } from "node:path";

/**
 * Whether `value` is, read as text alone, a path below the folder it is relative to: not absolute,
 * no drive, no network or device name, and no climb out with `..`. The Windows rules hold
 * everywhere, so a packet is judged the same on every machine.
 */
export function isLocalPath(value: string): boolean {
  if (value === "" || value.includes("\0") || /^[A-Za-z]:/.test(value) || win32.parse(value).root !== "") return false;
  const plain = win32.normalize(value);
  return plain !== ".." && !plain.startsWith("..\\");
}

/** Stands in the list of names still to follow where a link's target ends. */
const LINK_ENDS = Symbol("the end of a link's target");

const isBelow = (root: string, path: string): boolean => {
  const rel = relative(root, path);
  return rel === "" || (rel !== ".." && !rel.startsWith(`..${sep}`) && !isAbsolute(rel));
};

/**
 * Where `value` leads below `root`, with links followed one at a time, or `undefined` when it
 * leaves `root`. Nothing outside `root` is opened or looked up: on Windows a lookup of
 * `\\host\share` contacts that host and can offer it the person's login. `exists` is false when
 * part of the path is missing.
 */
export function followInside(root: string, value: string): { path: string; exists: boolean } | undefined {
  const top = realpathSync.native(root);
  const windows = sep === "\\";
  const split = (path: string) => path.split(windows ? /[\\/]/ : "/").filter((part) => part !== "" && part !== ".");
  // An absolute value is compared as text with both spellings of the root before anything is looked up.
  const start = [top, resolve(root)].find((base) => isBelow(base, resolve(base, value)));
  if (start === undefined) return undefined;
  const todo: (string | typeof LINK_ENDS)[] = split(relative(start, resolve(start, value)));
  let at = top;
  let linkedTo: string | undefined;
  for (let links = 0; todo.length > 0; ) {
    const part = todo.shift()!;
    if (part === LINK_ENDS) {
      if (!isBelow(top, at)) return undefined;
      linkedTo = at;
      continue;
    }
    if (part === "..") {
      // Back out of a link: Linux goes to the folder above its target, Windows to the one above the link.
      if (at === linkedTo) return undefined;
      at = dirname(at);
      continue;
    }
    if (windows && /[ .]$/.test(part)) return undefined; // some programs drop these when they open the path
    const next = join(at, part);
    if (isBelow(next, top)) {
      at = next === top || isBelow(top, next) ? top : next; // above the root, on the way back into it
      continue;
    }
    if (!isBelow(top, next)) return undefined;
    let stat;
    try {
      stat = lstatSync(next);
    } catch (e) {
      if (!["ENOENT", "ENOTDIR"].includes((e as NodeJS.ErrnoException).code ?? "")) throw e;
      const rest = todo.filter((name) => name !== LINK_ENDS);
      return rest.includes("..") ? undefined : { path: join(next, ...rest), exists: false };
    }
    if (!stat.isSymbolicLink()) {
      at = next;
      continue;
    }
    const target = readlinkSync(next);
    const from = parse(target).root;
    if (++links > 40 || (from !== "" && !isAbsolute(target))) return undefined;
    todo.unshift(...split(target.slice(from.length)), LINK_ENDS);
    linkedTo = undefined;
    if (from !== "") at = parse(resolve(at, target)).root;
  }
  return { path: at, exists: true };
}
