import { afterAll, describe, expect, spyOn, test } from "bun:test";
import * as fs from "node:fs";
import { mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { insideRoot, notOpened } from "./confine";

const base = mkdtempSync(join(tmpdir(), "confine-test-"));
const root = join(base, "copy");
mkdirSync(join(root, "src"), { recursive: true });
writeFileSync(join(root, "src", "a.ts"), "x");
writeFileSync(join(base, "secret.txt"), "s");
afterAll(() => rmSync(base, { recursive: true, force: true }));

describe("insideRoot", () => {
  test.each(["src/a.ts", "./src", ".", "@src/a.ts", "src/missing.ts", "src/../src/a.ts", join(root, "src", "a.ts")])("allows %s", (p) =>
    expect(insideRoot(root, p)).toBe(true));
  test.each(["../secret.txt", join(base, "secret.txt"), "src/../../secret.txt", "~", "~/x", homedir(), "..", "@../secret.txt", pathToFileURL(join(base, "secret.txt")).href, "@" + pathToFileURL(join(base, "secret.txt")).href])("refuses %s", (p) =>
    expect(insideRoot(root, p)).toBe(false));

  test("refuses a directory link inside the copy that points outside it", () => {
    symlinkSync(base, join(root, "linkdir"), "junction"); // a junction needs no privilege on Windows
    expect(insideRoot(root, "linkdir/secret.txt")).toBe(false);
    expect(insideRoot(root, "linkdir")).toBe(false);
  });

  test("refuses a file link inside the copy that points outside it", () => {
    try {
      symlinkSync(join(base, "secret.txt"), join(root, "link.txt"));
    } catch {
      console.warn("file symlinks need Developer Mode here; case not run");
      return;
    }
    expect(insideRoot(root, "link.txt")).toBe(false);
  });

  test("allows a name as Pi 1.12.0 reads it, and refuses one that either reading takes outside", () => {
    for (const p of ["src/a\u00a0b.ts", "@src", "@@x", "~x", "src/~"]) expect(insideRoot(root, p)).toBe(true);
    for (const p of ["@~", "@/etc/passwd", "@~/x", "FILE:///etc/passwd", "//host/share/x", "/\u00a0x"]) expect(insideRoot(root, p)).toBe(false);
  });

  test("looks nothing up outside the copy", () => {
    const outside = [join(base, "secret.txt"), "../secret.txt", "//host/share/x", "/net/host/x", "~/x", "@/etc/passwd", "src/../../secret.txt"];
    const seen: string[] = [];
    const spies = (["lstatSync", "statSync", "existsSync", "readlinkSync"] as const).map((name) => {
      const original = fs[name] as (...args: unknown[]) => unknown;
      return spyOn(fs, name).mockImplementation(((path: string, ...rest: unknown[]) => (seen.push(String(path)), original(path, ...rest))) as never);
    });
    try {
      expect(insideRoot(root, "src/a.ts")).toBe(true);
      expect(seen.length).toBeGreaterThan(0); // the spies see the lookups
      seen.length = 0;
      for (const p of outside) expect(insideRoot(root, p)).toBe(false);
      expect(seen).toEqual([]);
    } finally {
      for (const spy of spies) spy.mockRestore();
    }
  });
});

test("a file the reviewer says it read is compared with the files its tools opened", () => {
  const opened = ["src/a.ts"];
  expect(notOpened(root, ["src/a.ts", "./src/a.ts", "@src/a.ts", join(root, "src", "a.ts"), "src/a.ts:12-30"], opened)).toEqual([]);
  expect(notOpened(root, ["src/a.ts", "src", "src/b.ts", "../secret.txt", ""], opened)).toEqual(["src", "src/b.ts", "../secret.txt", ""]);
});
