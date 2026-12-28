import { expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { followInside, isLocalPath } from "./inside";

test("a path is judged as text, by the Windows rules too", () => {
  for (const path of ["a", "a/b.txt", "./a", "a/../b", "..a/b", "a b"]) expect(isLocalPath(path)).toBe(true);
  for (const path of ["", "..", "../a", "a/../../b", "/a", "\\a", "\\\\host\\share\\x", "//host/share/x", "\\\\?\\C:\\x", "C:\\a", "c:a", "..\\a", "a\0b"]) {
    expect(isLocalPath(path)).toBe(false);
  }
});

test.skipIf(process.platform === "win32")("a link that steps back out of another link is not followed", () => {
  const dir = realpathSync.native(mkdtempSync(join(tmpdir(), "inside-")));
  try {
    const at = join(dir, "root", "x", "y");
    for (const folder of [at, join(dir, "away"), join(dir, "root", "real")]) mkdirSync(folder, { recursive: true });
    for (const [name, target] of [["top", "../.."], ["packets", "top/../away"], ["same", "./../../real"], ["round", "same/../../away"], ["above", "../../.."], ["again", "above/root/real"], ["full", `${dir}/root/x/../real`], ["step", "../y/../../real"], ["over", "../../../root/real"], ["gone", "none/../same"]]) symlinkSync(target!, join(at, name!));
    expect(realpathSync(join(at, "packets"))).toBe(join(dir, "away")); // read as text alone it stays inside
    for (const name of ["packets", "round", "above", "again", "gone"]) expect(followInside(join(dir, "root"), `x/y/${name}`)).toBeUndefined();
    for (const name of ["same", "full", "step", "over"]) expect(followInside(join(dir, "root"), `x/y/${name}`)).toEqual({ path: join(dir, "root", "real"), exists: true });
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("links are followed only while they stay inside", () => {
  const dir = realpathSync.native(mkdtempSync(join(tmpdir(), "inside-")));
  try {
    const root = join(dir, "root");
    mkdirSync(join(root, "real"), { recursive: true });
    mkdirSync(join(dir, "root-other"));
    writeFileSync(join(root, "real", "f"), "");
    const link = (to: string, at: string) => symlinkSync(to, join(root, at), "junction");
    link(join(root, "real"), "in");
    link(join(dir, "root-other"), "out");
    link(join(root, "loop"), "loop");
    expect(followInside(root, "in/f")).toEqual({ path: join(root, "real", "f"), exists: true });
    expect(followInside(root, "")).toEqual({ path: root, exists: true });
    expect(followInside(root, join(root, "real", "f"))?.exists).toBe(true);
    expect(followInside(root, "real/none/x")).toEqual({ path: join(root, "real", "none", "x"), exists: false });
    for (const path of ["out", "out/f", "loop", "../root-other", dir, "//host/share"]) expect(followInside(root, path)).toBeUndefined();
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
