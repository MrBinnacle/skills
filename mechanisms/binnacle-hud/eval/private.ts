import { chmodSync, closeSync, fchmodSync, fstatSync, mkdirSync, openSync, statSync, writeFileSync } from "node:fs";

// The files these tools write quote private sessions, so only the person's own account may read
// them. Windows has no such modes: there a file takes the access rules of its folder.

/** Writes a file that only its owner can read. An existing one is closed to others before the text goes in. */
export function writePrivate(path: string, text: string) {
  const fd = openSync(path, "w", 0o600);
  try {
    if (fstatSync(fd).isFile()) fchmodSync(fd, 0o600);
    writeFileSync(fd, text);
  } finally {
    closeSync(fd);
  }
}

/** Makes a folder that only its owner can open, or closes an existing one of theirs to others. A shared one, such as /tmp, is refused. */
export function privateFolder(path: string) {
  mkdirSync(path, { recursive: true, mode: 0o700 });
  if (process.platform === "win32") return;
  const { mode, uid } = statSync(path);
  if (uid !== process.getuid!() || mode & 0o1000) throw new Error(`${path} is shared with other accounts, and the output quotes private sessions. Name a folder of your own.`);
  if (mode & 0o077) chmodSync(path, 0o700);
}
