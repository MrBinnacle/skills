import { describe, expect } from "bun:test";
import { appendFileSync, chmodSync, existsSync, mkdirSync, readFileSync, rmSync, statSync, symlinkSync, truncateSync, utimesSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { snapshotPacket, validateFilled } from "./close";
import { DIGEST_LIMIT, treeDigest } from "./digest";
import { END, extract, START } from "./packet";
import { fillScaffold, git, GIT_TIMEOUT, makeRepo, nodeExec, test } from "./testkit";
import { validatePacket } from "./validate";

interface FixtureFile { path: string; hex: string }
interface Fixture {
  committed: FixtureFile[]; staged: FixtureFile[]; changed: FixtureFile[]; deleted: string[]; executable: string[];
  link: { path: string; to: string }; excludes: string[]; digest: string; plain: string;
}
// The Python suite builds the same tree and expects the same values.
const FIXTURE: Fixture = JSON.parse(readFileSync(join(import.meta.dir, "../../skills/engineering/im-up/fixture-tree-digest.md"), "utf-8").split("```")[1].replace(/^json/, ""));
const WINDOWS = process.platform === "win32";

async function buildTree(plain: boolean): Promise<string> {
  const { root } = await makeRepo();
  const write = (files: FixtureFile[]) => {
    for (const file of files) {
      mkdirSync(dirname(join(root, file.path)), { recursive: true });
      writeFileSync(join(root, file.path), Buffer.from(file.hex, "hex"));
    }
  };
  await git(root, "rm", "-q", "README.md");
  write(FIXTURE.committed);
  await git(root, "add", "-A");
  await git(root, "commit", "-qm", "base");
  write(FIXTURE.staged);
  await git(root, "add", "-A");
  write(FIXTURE.changed);
  for (const path of FIXTURE.deleted) rmSync(join(root, path));
  if (!plain) {
    for (const path of FIXTURE.executable) chmodSync(join(root, path), 0o755);
    symlinkSync(FIXTURE.link.to, join(root, FIXTURE.link.path));
  }
  return root;
}

const digest = async (root: string, excludes = FIXTURE.excludes) => (await treeDigest(nodeExec, root, excludes)).value;

describe("treeDigest", () => {
  test("gives the value the Python validator gives for the shared tree", async () => {
    expect(await digest(await buildTree(true))).toBe(FIXTURE.plain);
    if (!WINDOWS) expect(await digest(await buildTree(false))).toBe(FIXTURE.digest);
  }, GIT_TIMEOUT);

  test("moves with each kind of change, and only with one", async () => {
    const root = await buildTree(WINDOWS);
    const at = (path: string) => join(root, path);
    const seen = async (label: string, change: () => unknown) => {
      const before = await digest(root);
      await change();
      expect([label, (await digest(root)) !== before]).toEqual([label, true]);
    };
    await seen("a second edit", () => writeFileSync(at("a file.txt"), "six\r\n"));
    await seen("a line ending", () => writeFileSync(at("a file.txt"), "six\n"));
    await seen("a file git calls clean", () => writeFileSync(at("untouched/deep.txt"), "x"));
    await seen("an untracked file", () => writeFileSync(at("new folder/größe.txt"), "x"));
    await seen("a file added to an untracked folder", () => writeFileSync(at("new folder/two"), ""));
    await seen("a deleted file that is back", () => writeFileSync(at("gone.txt"), "one\n"));
    await seen("the staged content", () => git(root, "add", "staged.txt"));
    if (!WINDOWS) {
      await seen("the executable bit", () => chmodSync(at("tool.sh"), 0o644));
      await seen("where a link points", () => { rmSync(at("a link")); symlinkSync("tool.sh", at("a link")); });
      await seen("a link replaced by a file", () => { rmSync(at("a link")); writeFileSync(at("a link"), "tool.sh"); });
      const odd = 'odd "name"\t\\.txt';
      await seen("a file with an odd name", () => writeFileSync(at(odd), "1"));
      await seen("an edit to that file", () => writeFileSync(at(odd), "2"));
      const bytes = Buffer.concat([Buffer.from(`${root}/bytes-`), Buffer.from([0xff])]);
      await seen("a file whose name is not UTF-8", () => writeFileSync(bytes, "1"));
      await seen("an edit to that one", () => writeFileSync(bytes, "2"));
    }
    const before = await digest(root);
    writeFileSync(at("ignored.txt"), "x");
    writeFileSync(at("packets/20260101T000000Z-aaaa.md"), "x");
    utimesSync(at("a file.txt"), 1, 1);
    expect(await digest(root)).toBe(before);
    expect(await digest(root, [])).not.toBe(before);
    expect(await digest(join(root, "untouched"), ["../packets"])).toBe(await digest(root, []));
    await seen("a file outside the folder it is asked from", () => writeFileSync(at("a file.txt"), "y"));
  }, GIT_TIMEOUT);

  test("runs no program the repository names and writes no index", async () => {
    if (WINDOWS) return;
    const { root } = await makeRepo();
    const ran = join(root, ".git", "ran");
    const hook = join(root, ".git", "hook.sh");
    writeFileSync(hook, `#!/bin/sh\necho x >> '${ran}'\ncat\n`, { mode: 0o755 });
    writeFileSync(join(root, ".gitattributes"), "*.txt filter=f diff=f\n");
    writeFileSync(join(root, "f.txt"), "one\n");
    await git(root, "add", "-A");
    await git(root, "commit", "-qm", "f");
    for (const key of ["filter.f.clean", "filter.f.process", "diff.f.textconv", "diff.f.command", "diff.external", "core.fsmonitor"]) {
      await git(root, "config", key, hook);
    }
    writeFileSync(join(root, "f.txt"), "two\n");
    utimesSync(join(root, "README.md"), 1, 1);
    const index = () => [readFileSync(join(root, ".git/index")).toString("hex"), statSync(join(root, ".git/index")).mtimeMs];
    const before = index();
    await treeDigest(nodeExec, root);
    expect(existsSync(ran)).toBe(false);
    expect(index()).toEqual(before);
  }, GIT_TIMEOUT);

  test("a file over the limit is held by size and date, and counted", async () => {
    const { root } = await makeRepo();
    const big = join(root, "big.bin");
    const limited = () => treeDigest(nodeExec, root, [], { left: 99n, unread: 0 });
    writeFileSync(big, "1".repeat(100));
    const first = await limited();
    expect([first.unread, (await treeDigest(nodeExec, root)).unread]).toEqual([1, 0]);
    expect((await limited()).value).toBe(first.value);
    writeFileSync(big, "2".repeat(101));
    expect((await limited()).value).not.toBe(first.value);
    writeFileSync(big, "3".repeat(100));
    utimesSync(big, 5, 5);
    expect((await limited()).value).not.toBe(first.value);
    // README.md holds 7 bytes: two files that fit one at a time do not both fit.
    writeFileSync(big, "4".repeat(95));
    expect((await limited()).unread).toBe(1);
  }, GIT_TIMEOUT);

  test("sees a change inside a submodule", async () => {
    const { root } = await makeRepo();
    const { root: other } = await makeRepo();
    await git(root, "-c", "protocol.file.allow=always", "submodule", "add", "-q", other, "sub");
    for (const change of [
      () => writeFileSync(join(root, "sub/README.md"), "in\n"),
      () => writeFileSync(join(root, "sub/README.md"), "on\n"),
      () => git(join(root, "sub"), "-c", "user.name=T", "-c", "user.email=t@e.x", "commit", "-q", "--allow-empty", "-m", "x"),
    ]) {
      const before = await digest(root);
      await change();
      expect(await digest(root)).not.toBe(before);
    }
  }, GIT_TIMEOUT);
});

describe("a packet closed on a dirty tree", () => {
  const config = { dir: ".pi/session-packets", receiverChecks: [], trustedProbeCommands: [], wakeConditions: [] };

  async function closed(dirty = true) {
    const { root } = await makeRepo();
    if (dirty) {
      writeFileSync(join(root, "README.md"), "changed once");
      mkdirSync(join(root, "new"));
      writeFileSync(join(root, "new/one.txt"), "1");
    }
    const snapshot = await snapshotPacket({ repoRoot: root, config, objective: "x", exec: nodeExec });
    if (!snapshot.ok) throw new Error(snapshot.error);
    fillScaffold(snapshot.path);
    const open = (edit = (repository: Record<string, unknown>) => repository) => {
      const text = readFileSync(snapshot.path, "utf-8");
      const manifest = extract(text);
      manifest.repository = edit(manifest.repository as Record<string, unknown>);
      const edited = text.slice(0, text.indexOf(START) + START.length) + JSON.stringify(manifest) + text.slice(text.indexOf(END));
      return validatePacket({ text: edited, packetPath: snapshot.path, mode: "receive", repoRoot: root, config, exec: nodeExec });
    };
    return { root, snapshot, open, repository: extract(readFileSync(snapshot.path, "utf-8")).repository as Record<string, unknown> };
  }

  for (const [label, name] of [["a second edit", "README.md"], ["a file added to an untracked folder", "new/two.txt"]] as const) {
    test(`is refused after ${label}, which git status does not show`, async () => {
      const { root, snapshot, open, repository } = await closed();
      expect(repository.tree_digest).toMatch(/^v1:[0-9a-f]{64}$/);
      expect(await open()).toMatchObject({ verdict: "ACCEPTED", notes: [] });
      const status = await git(root, "status", "--porcelain");
      await Bun.sleep(1100); // created_at has whole seconds
      appendFileSync(join(root, name), "again");
      expect(await git(root, "status", "--porcelain")).toBe(status);
      const receipt = await open();
      expect(receipt.verdict).toBe("REJECTED");
      expect(receipt.errors).toHaveLength(1);
      expect(receipt.errors[0]).toStartWith("tree drift: ");
      expect(receipt.errors[0]).toContain(`Files written since then: ${name}. Put it back`);
      const produced = await validateFilled({ snapshot, repoRoot: root, config, exec: nodeExec });
      expect(produced.errors.some((e) => e.startsWith("tree drift: "))).toBe(true);
    }, GIT_TIMEOUT);
  }

  test("from before the key is accepted with one note; a malformed key is refused", async () => {
    const { open } = await closed();
    const old = await open(({ tree_digest: _, ...rest }) => rest);
    expect(old.verdict).toBe("ACCEPTED");
    expect((old as { notes: string[] }).notes).toEqual([expect.stringContaining("no tree_digest")]);
    for (const value of [null, "", 1, `v1:${"0".repeat(63)}`, `v2:${"0".repeat(64)}`, `v1:${"0".repeat(64)}\n`, ["x"]]) {
      const receipt = await open((repository) => ({ ...repository, tree_digest: value }));
      expect([value, receipt.verdict]).toEqual([value, "REJECTED"]);
      expect(receipt.errors).toEqual(["repository.tree_digest must be `v1:` and 64 hex digits"]);
    }
  }, GIT_TIMEOUT);

  test("says so when a file was too large to read", async () => {
    const { root, open } = await closed();
    writeFileSync(join(root, "new/huge.bin"), "");
    truncateSync(join(root, "new/huge.bin"), DIGEST_LIMIT + 1);
    const now = await digest(root, [config.dir]);
    expect(await open((repository) => ({ ...repository, tree_digest: now }))).toMatchObject({
      verdict: "ACCEPTED",
      notes: ["1 file(s) were compared by size and modification time only: tree_digest reads at most 256 MB"],
    });
  }, GIT_TIMEOUT);

  test("is not what a clean tree gives: no digest, no note", async () => {
    const { open, repository } = await closed(false);
    expect("tree_digest" in repository).toBe(false);
    expect(await open()).toMatchObject({ verdict: "ACCEPTED", notes: [] });
  }, GIT_TIMEOUT);
});
