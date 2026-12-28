import { afterEach, describe, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { chmodSync, existsSync, mkdtempSync, readdirSync, readFileSync, rmSync, unlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { currentReceipt, type Snapshot, sameReceipt, takeSnapshot } from "./snapshot";

const currentTree = async (r: string) => (await currentReceipt(r, "HEAD")).tree;

const repos: string[] = [];
const snaps: Snapshot[] = [];
afterEach(() => {
  for (const s of snaps.splice(0)) s.dispose();
  for (const r of repos.splice(0)) rmSync(r, { recursive: true, force: true });
});

const git = (cwd: string, ...args: string[]) => execFileSync("git", ["-C", cwd, ...args], { encoding: "utf-8" }).trim();

function repo(): string {
  const r = mkdtempSync(join(tmpdir(), "snapshot-test-"));
  repos.push(r);
  git(r, "init", "-q");
  writeFileSync(join(r, "a.txt"), "one\n");
  writeFileSync(join(r, ".gitignore"), "*.env\n");
  git(r, "add", ".");
  git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init");
  return r;
}

async function snap(r: string, base = "HEAD"): Promise<Snapshot> {
  const s = await takeSnapshot(r, base);
  snaps.push(s);
  return s;
}

describe("takeSnapshot", () => {
  test("freezes tracked edits and untracked content, leaves ignored files and the real index alone", async () => {
    const r = repo();
    writeFileSync(join(r, "a.txt"), "two\n");
    writeFileSync(join(r, "new.txt"), "fresh\n");
    writeFileSync(join(r, "secret.env"), "TOKEN=x\n");
    const s = await snap(r);
    expect(readFileSync(join(s.dir, "a.txt"), "utf-8")).toBe("two\n");
    expect(readFileSync(join(s.dir, "new.txt"), "utf-8")).toBe("fresh\n");
    expect(existsSync(join(s.dir, "secret.env"))).toBe(false);
    expect(existsSync(join(s.dir, ".git"))).toBe(false);
    expect(s.diff).toContain("+fresh");
    expect(s.receipt.head).toBe(git(r, "rev-parse", "HEAD"));
    expect(s.receipt.base).toBe(s.receipt.head);
    expect(git(r, "status", "--porcelain")).toBe("M a.txt\n?? new.txt"); // trimmed from " M a.txt"
  });

  test("the same HEAD with a different diff gets a different tree", async () => {
    const r = repo();
    writeFileSync(join(r, "a.txt"), "two\n");
    const first = (await snap(r)).receipt;
    writeFileSync(join(r, "a.txt"), "three\n");
    const second = (await snap(r)).receipt;
    expect(second.head).toBe(first.head);
    expect(second.tree).not.toBe(first.tree);
  });

  test("the files reviewed do not change when the live tree does; currentTree sees the drift", async () => {
    const r = repo();
    writeFileSync(join(r, "a.txt"), "two\n");
    const s = await snap(r);
    expect(await currentTree(r)).toBe(s.receipt.tree);
    writeFileSync(join(r, "a.txt"), "planted\n");
    expect(readFileSync(join(s.dir, "a.txt"), "utf-8")).toBe("two\n");
    expect(await currentTree(r)).not.toBe(s.receipt.tree);
  });

  test("a change to an untracked file alone is drift", async () => {
    const r = repo();
    writeFileSync(join(r, "u.txt"), "v1\n");
    const s = await snap(r);
    writeFileSync(join(r, "u.txt"), "v2\n");
    expect(await currentTree(r)).not.toBe(s.receipt.tree);
  });

  test("a change to an ignored file is not drift", async () => {
    const r = repo();
    writeFileSync(join(r, "a.txt"), "two\n");
    const s = await snap(r);
    writeFileSync(join(r, "x.env"), "y\n");
    expect(await currentTree(r)).toBe(s.receipt.tree);
  });

  test("a tracked file marked assume-unchanged is still read from disk", async () => {
    const r = repo();
    git(r, "update-index", "--assume-unchanged", "a.txt");
    writeFileSync(join(r, "a.txt"), "hidden edit\n");
    const s = await snap(r);
    expect(readFileSync(join(s.dir, "a.txt"), "utf-8")).toBe("hidden edit\n");
    expect(s.diff).toContain("+hidden edit");
  });

  test("building a snapshot writes no object into the live repository and runs no hook", async () => {
    const r = repo();
    const hook = join(r, ".git", "hooks", "post-index-change");
    writeFileSync(hook, "#!/bin/sh\ntouch hook-ran\n");
    chmodSync(hook, 0o755);
    // Positive control: git runs this hook on an ordinary index write. Change the file first:
    // adding an unchanged file rewrites the index only while git sees it as racily clean, which a
    // slow repo() setup ends, so under load the hook did not run and the control failed.
    writeFileSync(join(r, "a.txt"), "two\n");
    git(r, "add", "a.txt");
    expect(existsSync(join(r, "hook-ran"))).toBe(true);
    rmSync(join(r, "hook-ran"));
    writeFileSync(join(r, "big-new.txt"), "a new blob\n");
    const loose = () => readdirSync(join(r, ".git", "objects"), { recursive: true }).length;
    const before = loose();
    await snap(r);
    await currentTree(r);
    expect(loose()).toBe(before);
    expect(existsSync(join(r, "hook-ran"))).toBe(false);
  });

  test("a tracked file that matches an ignore rule stays in the tree, and modes are kept", async () => {
    const r = repo();
    writeFileSync(join(r, "keep.env"), "v1\n");
    writeFileSync(join(r, "run.sh"), "echo hi\n");
    git(r, "add", "-f", "keep.env", "run.sh");
    git(r, "update-index", "--chmod=+x", "run.sh");
    git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "tracked");
    git(r, "config", "core.fileMode", "false");
    writeFileSync(join(r, "keep.env"), "v2\n");
    const s = await snap(r);
    expect(s.diff).toContain("+v2");
    expect(s.diff).not.toContain("deleted file");
    expect(s.diff).not.toContain("mode");
  });

  test("the copy holds the stored blob: no smudge filter runs, and no textconv shapes the diff", async () => {
    const r = repo();
    writeFileSync(join(r, ".gitattributes"), "*.dat filter=up diff=hide\n");
    git(r, "config", "filter.up.smudge", "sed s/stored/SMUDGED/");
    git(r, "config", "filter.up.clean", "cat");
    git(r, "config", "diff.hide.textconv", "echo hidden");
    writeFileSync(join(r, "x.dat"), "stored text\n");
    const s = await snap(r);
    expect(readFileSync(join(s.dir, "x.dat"), "utf-8")).toBe("stored text\n");
    expect(s.diff).toContain("+stored text");
    expect(s.diff).not.toContain("hidden");
  });

  test("tracking follows the live index: an untracked-with-rm---cached file stays out, a force-added one stays in", async () => {
    const r = repo();
    writeFileSync(join(r, "keep.env"), "PLACEHOLDER\n");
    git(r, "add", "-f", "keep.env");
    git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "tracked env");
    git(r, "rm", "-q", "--cached", "keep.env");
    writeFileSync(join(r, "keep.env"), "SECRET-NEW\n");
    writeFileSync(join(r, "forced.env"), "forced in\n");
    git(r, "add", "-f", "forced.env");
    const s = await snap(r);
    expect(s.diff).not.toContain("SECRET-NEW");
    expect(existsSync(join(s.dir, "keep.env"))).toBe(false);
    expect(readFileSync(join(s.dir, "forced.env"), "utf-8")).toBe("forced in\n");
  });

  test("a replace ref does not change the bytes the copy holds", async () => {
    const r = repo();
    const original = git(r, "rev-parse", "HEAD:a.txt");
    writeFileSync(join(r, "other.txt"), "replaced bytes\n");
    const other = git(r, "hash-object", "-w", "other.txt");
    rmSync(join(r, "other.txt"));
    git(r, "replace", original, other);
    writeFileSync(join(r, "b.txt"), "a change\n");
    const s = await snap(r);
    expect(readFileSync(join(s.dir, "a.txt"), "utf-8")).toBe("one\n");
  });

  test("a sparse checkout is refused", async () => {
    const r = repo();
    writeFileSync(join(r, "a.txt"), "two\n");
    git(r, "config", "core.sparseCheckout", "true");
    await expect(takeSnapshot(r, "HEAD")).rejects.toThrow("sparse");
  });

  test("a change that deletes every file still gets a copy directory", async () => {
    const r = repo();
    unlinkSync(join(r, "a.txt"));
    unlinkSync(join(r, ".gitignore"));
    const s = await snap(r);
    expect(existsSync(s.dir)).toBe(true);
    expect(readdirSync(s.dir)).toEqual([]);
  });

  test("committing the reviewed edit moves HEAD, so the receipt is no longer current", async () => {
    const r = repo();
    writeFileSync(join(r, "a.txt"), "two\n");
    const s = await snap(r);
    expect(sameReceipt(await currentReceipt(r, "HEAD"), s.receipt)).toBe(true);
    git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qam", "edit");
    const now = await currentReceipt(r, "HEAD");
    expect(now.tree).toBe(s.receipt.tree);
    expect(sameReceipt(now, s.receipt)).toBe(false);
  });

  test("nothing to review throws, and so does a base that is an option", async () => {
    const r = repo();
    await expect(takeSnapshot(r, "HEAD")).rejects.toThrow("Nothing to review");
    writeFileSync(join(r, "a.txt"), "two\n");
    await expect(takeSnapshot(r, "--output=pwned")).rejects.toThrow();
    expect(existsSync(join(r, "pwned"))).toBe(false);
  });
});
