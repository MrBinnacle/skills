import { afterAll, describe, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { insideRoot } from "./confine";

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
});
