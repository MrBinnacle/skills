import { describe, expect } from "bun:test";
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, join } from "node:path";
import { type Snapshot, snapshotPacket, validateFilled } from "./close";
import { extract } from "./packet";
import type { Exec } from "./repo";
import type { PacketConfig } from "./settings";
import { listPackets, publishPacket } from "./store";
import { cloneRepo, fillScaffold, git, makeRemote, makeRepo, nodeExec, test } from "./testkit";
import { validatePacket } from "./validate";

const REF = "session-log";
const config = (over: Partial<PacketConfig> = {}): PacketConfig => ({
  dir: ".pi/session-packets", receiverChecks: [], trustedProbeCommands: [], wakeConditions: [],
  store: { kind: "branch", ref: REF, worktree: "var/session-log-worktree" }, ...over,
});

async function close(root: string, cfg: PacketConfig, second = 0): Promise<Snapshot> {
  const now = new Date(Date.UTC(2026, 0, 1, 0, 0, second));
  const result = await snapshotPacket({ repoRoot: root, config: cfg, objective: "Ship it", exec: nodeExec, now });
  if (!result.ok) throw new Error(result.error);
  fillScaffold(result.path);
  const receipt = await validateFilled({ snapshot: result, repoRoot: root, config: cfg, exec: nodeExec });
  if (receipt.verdict !== "ACCEPTED") throw new Error(JSON.stringify(receipt));
  return result;
}

/** Git on Windows is slow; a store test runs dozens of git processes and two clones. */
const SLOW = 30_000;

const refExists = async (cwd: string, ref: string) =>
  (await nodeExec("git", ["rev-parse", "--verify", "--quiet", ref], { cwd })).code === 0;

describe("branch store", () => {
  test("close writes into a private worktree on an orphan branch; publish commits and pushes it", async () => {
    const { root } = await makeRepo();
    const bare = await makeRemote(root);
    const snap = await close(root, config());
    const worktree = join(root, "var", "session-log-worktree");
    expect(snap.path.startsWith(worktree)).toBe(true);
    expect(basename(snap.path)).toMatch(/^\d{8}T\d{6}Z-[0-9a-f]{8}\.md$/);
    expect(await git(worktree, "branch", "--show-current")).toBe(REF);
    expect(readFileSync(join(root, ".git", "info", "exclude"), "utf-8")).toContain("/var/session-log-worktree/");
    expect(await git(root, "status", "--porcelain")).toBe("");
    expect((extract(readFileSync(snap.path, "utf-8")).repository as { status_porcelain: string }).status_porcelain).toBe("");

    const published = await publishPacket({ repoRoot: root, config: config(), path: snap.path, exec: nodeExec });
    expect(published.status).toBe("pushed");
    expect(await git(bare, "ls-tree", "--name-only", REF)).toBe(basename(snap.path));
    // Orphan: the store shares no history with the code.
    expect((await nodeExec("git", ["merge-base", "main", REF], { cwd: root })).code).not.toBe(0);
  }, SLOW);

  test("open on another clone reads the latest packet from origin after a fetch", async () => {
    const { root } = await makeRepo();
    const bare = await makeRemote(root);
    const snap = await close(root, config());
    await publishPacket({ repoRoot: root, config: config(), path: snap.path, exec: nodeExec });

    const other = await cloneRepo(bare);
    const listing = await listPackets({ repoRoot: other, config: config(), exec: nodeExec });
    expect(listing.packets.map((p) => p.name)).toEqual([basename(snap.path)]);
    const latest = listing.packets[0]!;
    const text = await latest.read();
    expect(extract(text).packet_id).toBe(snap.packetId);
    const receipt = await validatePacket({ text, packetPath: latest.source, mode: "receive", repoRoot: other, config: config(), exec: nodeExec, listing });
    expect(receipt.errors).toEqual([]);
    expect(receipt.verdict).toBe("ACCEPTED");
  }, SLOW);

  test("only a file named like a packet is listed, in the directory and on the store branch", async () => {
    const { root } = await makeRepo();
    const dir = config({ store: { kind: "dir" } });
    const snap = await close(root, dir);
    for (const name of ["README.md", "zz.md", "20270101.md", "20270101T000000Z-x.md.bak"]) writeFileSync(join(root, dir.dir, name), "notes");
    expect((await listPackets({ repoRoot: root, config: dir, exec: nodeExec })).packets.map((p) => p.name)).toEqual([basename(snap.path)]);

    await makeRemote(root);
    const stored = await close(root, config({ chain: true }), 1);
    await publishPacket({ repoRoot: root, config: config(), path: stored.path, exec: nodeExec });
    const worktree = join(root, "var", "session-log-worktree");
    writeFileSync(join(worktree, "README.md"), "notes");
    await git(worktree, "add", "README.md");
    await git(worktree, "commit", "-q", "-m", "about this branch");
    expect((await listPackets({ repoRoot: root, config: config(), exec: nodeExec })).packets.map((p) => p.name)).toEqual([basename(stored.path)]);
  }, SLOW);

  test("an offline push warns and does not refuse; the next open reports the packet unpushed", async () => {
    const { root } = await makeRepo();
    await git(root, "remote", "add", "origin", join(tmpdir(), "session-packet-no-such-remote.git"));
    const snap = await close(root, config());
    const published = await publishPacket({ repoRoot: root, config: config(), path: snap.path, exec: nodeExec });
    expect(published.status).toBe("unpushed");
    expect(published.message).toContain("unpushed");
    expect(await git(root, "ls-tree", "--name-only", REF)).toBe(basename(snap.path));

    const listing = await listPackets({ repoRoot: root, config: config(), exec: nodeExec });
    expect(listing.packets[0]?.name).toBe(basename(snap.path));
    const text = await listing.packets[0]!.read();
    const receipt = await validatePacket({ text, packetPath: listing.packets[0]!.source, mode: "receive", repoRoot: root, config: config(), exec: nodeExec, listing });
    expect(receipt.verdict).toBe("ACCEPTED");
    expect(receipt.notes?.some((n) => n.startsWith("packet unpushed:"))).toBe(true);
  }, SLOW);

  test("a non-fast-forward push is resolved by fetch and rebase", async () => {
    const chain = config({ chain: true });
    const { root: a } = await makeRepo();
    const bare = await makeRemote(a);
    const p1 = await close(a, chain, 0);
    expect((await publishPacket({ repoRoot: a, config: chain, path: p1.path, exec: nodeExec })).status).toBe("pushed");

    const b = await cloneRepo(bare);
    const p2 = await close(b, chain, 1); // B's store worktree starts from origin's store, holding p1
    const p3 = await close(a, chain, 2);
    expect((await publishPacket({ repoRoot: a, config: chain, path: p3.path, exec: nodeExec })).status).toBe("pushed");

    const published = await publishPacket({ repoRoot: b, config: chain, path: p2.path, exec: nodeExec });
    expect(published.status).toBe("pushed");
    expect(published.message).toContain("rebase");
    expect((await git(bare, "ls-tree", "--name-only", REF)).split("\n").sort()).toEqual(
      [p1, p2, p3].map((p) => basename(p.path)).sort(),
    );
  }, SLOW);

  test("without the chain, a HEAD a stored packet already claims is refused", async () => {
    const { root } = await makeRepo();
    await makeRemote(root);
    const snap = await close(root, config());
    await publishPacket({ repoRoot: root, config: config(), path: snap.path, exec: nodeExec });
    const again = await snapshotPacket({ repoRoot: root, config: config(), objective: "x", exec: nodeExec });
    expect(again.ok).toBe(false);
    if (!again.ok) expect(again.error).toContain(`already claimed by prior packet ${basename(snap.path)}`);

    // A stored packet is not its own prior.
    const listing = await listPackets({ repoRoot: root, config: config(), exec: nodeExec });
    const stored = listing.packets[0]!;
    const receipt = await validatePacket({ text: await stored.read(), packetPath: stored.source, mode: "produce", repoRoot: root, config: config(), exec: nodeExec, listing });
    expect(receipt.errors).toEqual([]);
  }, SLOW);

  test("git older than 2.42 is refused with the version requirement, and no worktree is made", async () => {
    const { root } = await makeRepo();
    const oldGit: Exec = (command, args, options) =>
      command === "git" && args[0] === "--version"
        ? Promise.resolve({ code: 0, stdout: "git version 2.30.1\n", stderr: "" })
        : nodeExec(command, args, options);
    const result = await snapshotPacket({ repoRoot: root, config: config(), objective: "x", exec: oldGit });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toContain("the branch store needs git 2.42 or later (git worktree add --orphan); found 2.30.1");
    expect(existsSync(join(root, "var", "session-log-worktree"))).toBe(false);
  }, SLOW);

  test("a packet carrying an email address or a token is refused before the store commit; nothing is committed or pushed", async () => {
    const { root } = await makeRepo();
    const bare = await makeRemote(root);
    const snap = await close(root, config());
    const original = readFileSync(snap.path, "utf-8");
    for (const leak of ["Ask someone@example.org about it.", `token ghp_${"a".repeat(36)}`]) {
      writeFileSync(snap.path, `${original}\n${leak}\n`);
      const published = await publishPacket({ repoRoot: root, config: config(), path: snap.path, exec: nodeExec });
      expect(published.status).toBe("refused");
      expect(await refExists(root, `refs/heads/${REF}`)).toBe(false);
      expect(await refExists(bare, `refs/heads/${REF}`)).toBe(false);
    }
  }, SLOW);
});

describe("branch store: the bytes committed are the bytes validated", () => {
  test("produce validation with a branch store refuses an email address, so the agent gets a correction turn", async () => {
    const { root } = await makeRepo();
    await makeRemote(root);
    const snap = await snapshotPacket({ repoRoot: root, config: config(), objective: "Ship it", exec: nodeExec });
    if (!snap.ok) throw new Error(snap.error);
    fillScaffold(snap.path);
    writeFileSync(snap.path, `${readFileSync(snap.path, "utf-8")}\nAsk someone@example.org about it.\n`);
    const receipt = await validateFilled({ snapshot: snap, repoRoot: root, config: config(), exec: nodeExec });
    expect(receipt.verdict).toBe("REJECTED");
    expect(receipt.errors).toContain("email address or contact string detected");
  }, SLOW);

  test("the dir store's produce validation is unchanged: an email address is not refused there", async () => {
    const { root } = await makeRepo();
    const dirConfig: PacketConfig = { dir: ".pi/session-packets", receiverChecks: [], trustedProbeCommands: [], wakeConditions: [] };
    const snap = await snapshotPacket({ repoRoot: root, config: dirConfig, objective: "Ship it", exec: nodeExec });
    if (!snap.ok) throw new Error(snap.error);
    fillScaffold(snap.path);
    writeFileSync(snap.path, `${readFileSync(snap.path, "utf-8")}\nAsk someone@example.org about it.\n`);
    const receipt = await validateFilled({ snapshot: snap, repoRoot: root, config: dirConfig, exec: nodeExec });
    expect(receipt.verdict).toBe("ACCEPTED");
  });

  test("a packet file changed after validation is refused; nothing is committed or pushed", async () => {
    const { root } = await makeRepo();
    const bare = await makeRemote(root);
    const snap = await close(root, config());
    const validated = readFileSync(snap.path, "utf-8");
    writeFileSync(snap.path, `${validated}\nEdited after validation.\n`);
    const published = await publishPacket({ repoRoot: root, config: config(), path: snap.path, text: validated, exec: nodeExec });
    expect(published.status).toBe("refused");
    expect(published.message).toContain("changed since it was validated");
    expect(await refExists(root, `refs/heads/${REF}`)).toBe(false);
    expect(await refExists(bare, `refs/heads/${REF}`)).toBe(false);
  }, SLOW);

  test("a store commit is refused unless the staged set is exactly the packet file", async () => {
    const { root } = await makeRepo();
    const bare = await makeRemote(root);
    const snap = await close(root, config());
    const worktree = join(root, "var", "session-log-worktree");
    writeFileSync(join(worktree, "stray.md"), "never scanned");
    await git(worktree, "add", "stray.md");
    const published = await publishPacket({ repoRoot: root, config: config(), path: snap.path, text: readFileSync(snap.path, "utf-8"), exec: nodeExec });
    expect(published.status).toBe("refused");
    expect(published.message).toContain("stray.md");
    expect(await refExists(root, `refs/heads/${REF}`)).toBe(false);
    expect(await refExists(bare, `refs/heads/${REF}`)).toBe(false);
  }, SLOW);
});

describe("branch store: a packet reaches only its own project's repository", () => {
  const worktreeOf = (root: string) => join(root, "var", "session-log-worktree");
  const at = (worktree: string) => config({ store: { kind: "branch", ref: REF, worktree } });
  const attempt = (root: string, cfg: PacketConfig) => snapshotPacket({ repoRoot: root, config: cfg, objective: "x", exec: nodeExec });
  const publish = (root: string, cfg: PacketConfig, snap: Snapshot) =>
    publishPacket({ repoRoot: root, config: cfg, path: snap.path, text: readFileSync(snap.path, "utf-8"), exec: nodeExec });
  const packetsIn = (dir: string) => readdirSync(dir).filter((name) => name.endsWith(".md"));

  /** Project B with a store of its own, holding one pushed packet. */
  async function otherProject() {
    const { root } = await makeRepo("another project");
    const bare = await makeRemote(root);
    const snap = await close(root, config());
    await publish(root, config(), snap);
    return { root, bare, worktree: worktreeOf(root), tip: await git(bare, "rev-parse", REF), names: packetsIn(worktreeOf(root)) };
  }

  test("another project's store with the same branch name is refused before a packet is written there", async () => {
    const b = await otherProject();
    const { root } = await makeRepo();
    const bare = await makeRemote(root);
    const result = await attempt(root, at(b.worktree));
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toContain("belongs to another repository");
    expect(packetsIn(b.worktree)).toEqual(b.names);
    expect(await git(b.bare, "rev-parse", REF)).toBe(b.tip);

    // Control: the same project with a path of its own publishes to its own origin and to no other.
    const own = at(join(root, "var", "own-store"));
    const snap = await close(root, own);
    expect((await publish(root, own, snap)).status).toBe("pushed");
    expect(await git(bare, "ls-tree", "--name-only", REF)).toBe(basename(snap.path));
    expect(await git(b.bare, "rev-parse", REF)).toBe(b.tip);
  }, SLOW);

  test("a store swapped for another project's between close and publish is refused; nothing is committed or pushed", async () => {
    const b = await otherProject();
    const { root } = await makeRepo();
    const bare = await makeRemote(root);
    const snap = await close(root, config());
    const text = readFileSync(snap.path, "utf-8");
    renameSync(worktreeOf(root), `${worktreeOf(root)}-moved`);
    await git(b.root, "worktree", "move", b.worktree, worktreeOf(root));
    writeFileSync(snap.path, text);
    const published = await publish(root, config(), snap);
    expect(published.status).toBe("refused");
    expect(published.message).toContain("belongs to another repository");
    expect(await git(b.root, "rev-parse", REF)).toBe(b.tip);
    expect(await git(b.bare, "rev-parse", REF)).toBe(b.tip);
    expect(await refExists(bare, `refs/heads/${REF}`)).toBe(false);
  }, SLOW);

  test("a store that starts to push elsewhere after the commit is not pushed", async () => {
    const b = await otherProject();
    const { root } = await makeRepo();
    const bare = await makeRemote(root);
    await git(root, "config", "extensions.worktreeConfig", "true");
    // Another machine's packet is on origin, so the first push is refused and publish retries after a rebase.
    const other = await cloneRepo(bare);
    const chain = config({ chain: true });
    const snap = await close(root, chain);
    await publish(other, chain, await close(other, chain, 1));
    const tip = await git(bare, "rev-parse", REF);
    for (const step of ["commit", "rebase"]) {
      const redirect: Exec = async (command, args, options) => {
        const result = await nodeExec(command, args, options);
        if (args[0] === step) await git(worktreeOf(root), "config", "--worktree", "remote.origin.pushurl", b.bare);
        return result;
      };
      const next = step === "commit" ? snap : await close(root, chain, 2);
      const published = await publishPacket({ repoRoot: root, config: chain, path: next.path, exec: redirect });
      expect(published.status).toBe("unpushed");
      expect(published.message).toContain("different origin");
      expect(await git(b.bare, "rev-parse", REF)).toBe(b.tip);
      expect(await git(bare, "rev-parse", REF)).toBe(tip);
      await git(worktreeOf(root), "config", "--worktree", "--unset", "remote.origin.pushurl");
    }
  }, SLOW);

  test("a store on another branch is refused at publish, before the commit", async () => {
    const { root } = await makeRepo();
    const bare = await makeRemote(root);
    const snap = await close(root, config());
    await git(worktreeOf(root), "checkout", "-q", "--orphan", "other");
    const published = await publish(root, config(), snap);
    expect(published.status).toBe("refused");
    expect(published.message).toContain("is on other, not session-log");
    expect(await refExists(bare, `refs/heads/${REF}`)).toBe(false);
  }, SLOW);

  test("a private clone of this project, on a branch of the same name, is not its store", async () => {
    const { root } = await makeRepo();
    const bare = await makeRemote(root);
    await publish(root, config(), await close(root, config()));
    const tip = await git(bare, "rev-parse", REF);
    writeFileSync(join(root, "next"), "x");
    await git(root, "add", "next");
    await git(root, "commit", "-qm", "next");
    const clone = await cloneRepo(bare);
    await git(clone, "checkout", "-q", REF);
    const result = await attempt(root, at(clone));
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toContain("belongs to another repository");
    expect(await git(bare, "rev-parse", REF)).toBe(tip);
  }, SLOW);

  test("a copy of the store's directory is not the registered worktree", async () => {
    const { root } = await makeRepo();
    await makeRemote(root);
    await publish(root, config(), await close(root, config()));
    writeFileSync(join(root, "next"), "x");
    await git(root, "add", "next");
    await git(root, "commit", "-qm", "next");
    const copy = join(root, "var", "copy");
    cpSync(worktreeOf(root), copy, { recursive: true });
    const result = await attempt(root, at(copy));
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toContain("not a registered worktree");
  }, SLOW);

  test("a store whose own push address differs from the project's is refused before a packet is written", async () => {
    const b = await otherProject();
    const { root } = await makeRepo();
    await makeRemote(root);
    await publish(root, config(), await close(root, config()));
    writeFileSync(join(root, "next"), "x");
    await git(root, "add", "next");
    await git(root, "commit", "-qm", "next");
    const before = packetsIn(worktreeOf(root));
    await git(root, "config", "extensions.worktreeConfig", "true");
    await git(worktreeOf(root), "config", "--worktree", "remote.origin.pushurl", b.bare);
    const result = await attempt(root, config());
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toContain("different origin");
    expect(packetsIn(worktreeOf(root))).toEqual(before);
    expect(await git(b.bare, "rev-parse", REF)).toBe(b.tip);

    // Control: with the same address again, the same store accepts the next packet.
    await git(worktreeOf(root), "config", "--worktree", "--unset", "remote.origin.pushurl");
    expect((await publish(root, config(), await close(root, config(), 5))).status).toBe("pushed");
  }, SLOW);

  test("a relative origin, which git resolves against the store's own directory, is refused; the absolute one is pushed", async () => {
    const { root } = await makeRepo();
    const bare = await makeRemote(root);
    // From the project `../<name>` is its origin. From the store it names a directory inside the project.
    await git(root, "remote", "set-url", "origin", `../${basename(bare)}`);
    const decoy = join(root, "var", basename(bare));
    mkdirSync(decoy, { recursive: true });
    await git(decoy, "init", "-q", "--bare");
    writeFileSync(join(root, ".git", "info", "exclude"), "/var/\n");
    const result = await attempt(root, config());
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toContain("absolute origin URL");
    expect(await refExists(decoy, `refs/heads/${REF}`)).toBe(false);

    await git(root, "remote", "set-url", "origin", bare);
    expect((await publish(root, config(), await close(root, config()))).status).toBe("pushed");
    expect(await refExists(bare, `refs/heads/${REF}`)).toBe(true);
    expect(await refExists(decoy, `refs/heads/${REF}`)).toBe(false);
  }, SLOW);
});
