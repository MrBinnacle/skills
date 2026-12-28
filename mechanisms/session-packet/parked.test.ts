import { describe, expect } from "bun:test";
import { mkdirSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, join } from "node:path";
import { extract, validateStructure } from "./packet";
import { verifyParked } from "./parked";
import { fixture, git, GIT_TIMEOUT, makeRemote, makeRepo, nodeExec, ownTempDir, renderPacket, test } from "./testkit";
import { validatePacket } from "./validate";

const parkedPacket = (parked: unknown) => {
  const m = extract(fixture("fixture-clean.md"));
  m.parked = parked;
  return m;
};
const structureErrors = (parked: unknown) => {
  const m = parkedPacket(parked);
  return validateStructure(m, renderPacket(m));
};
const entry = (kind: string, ref: string) => ({ kind, ref, reason: "parked for later" });

describe("parked[] structure", () => {
  test("a packet without parked has no parked errors (the default packet is unchanged)", () => {
    expect(validateStructure(extract(fixture("fixture-clean.md")), fixture("fixture-clean.md"))).toEqual([]);
  });

  test("well-formed entries of every kind pass", () => {
    expect(structureErrors([
      entry("branch-exists", "wip"), entry("remote-branch-exists", "wip"),
      entry("stash-exists", "0123abc"), entry("worktree-exists", "../wt"),
    ])).toEqual([]);
  });

  test.each([
    ["not an array", "wip", "parked must be an array"],
    ["an unknown kind", [entry("tag-exists", "v1")], "parked[0].kind must be one of branch-exists, remote-branch-exists, stash-exists, worktree-exists"],
    ["no ref or reason", [{ kind: "branch-exists", ref: "", reason: "" }], "parked[0] lacks ref or reason"],
    ["a short stash ref", [entry("stash-exists", "abc")], "parked[0] stash-exists ref must be a stash commit SHA of at least 7 hex characters"],
  ])("%s is rejected", (_name, parked, expected) => {
    expect(structureErrors(parked)).toContain(expected);
  });

  test("a stash@{n} ref is rejected with the command that records a stable SHA", () => {
    const errors = structureErrors([entry("stash-exists", "stash@{0}")]);
    expect(errors.some((e) => e.startsWith("parked[0] stash-exists ref stash@{0} renumbers") && e.includes("git rev-parse stash@{0}"))).toBe(true);
  });
});

describe("verifyParked (real git repo)", () => {
  test("branch-exists holds for a local branch and fails for a missing one", async () => {
    const { root } = await makeRepo();
    await git(root, "branch", "wip");
    const result = await verifyParked({ data: parkedPacket([entry("branch-exists", "wip"), entry("branch-exists", "missing")]), repoRoot: root, exec: nodeExec });
    expect(result.errors).toEqual(["parked[1] branch-exists probe failed: missing (parked for later)"]);
  }, GIT_TIMEOUT);

  test("remote-branch-exists checks origin; an unreachable origin is a note", async () => {
    const { root } = await makeRepo();
    await makeRemote(root);
    await git(root, "push", "-q", "origin", "main:wip");
    const ok = await verifyParked({ data: parkedPacket([entry("remote-branch-exists", "wip"), entry("remote-branch-exists", "nope")]), repoRoot: root, exec: nodeExec });
    expect(ok.errors).toEqual(["parked[1] remote-branch-exists probe failed: nope (parked for later)"]);

    const offline = (await makeRepo()).root;
    await git(offline, "remote", "add", "origin", join(tmpdir(), "session-packet-no-such-remote.git"));
    const result = await verifyParked({ data: parkedPacket([entry("remote-branch-exists", "wip")]), repoRoot: offline, exec: nodeExec });
    expect(result.errors).toEqual([]);
    expect(result.notes.some((n) => n.startsWith("parked[0] remote-branch-exists not verified: could not reach origin"))).toBe(true);
  }, GIT_TIMEOUT);

  test("stash-exists matches a stash commit SHA prefix", async () => {
    const { root } = await makeRepo();
    writeFileSync(join(root, "README.md"), "stashed edit");
    await git(root, "stash", "push", "-q", "-m", "parked edit");
    const sha = await git(root, "rev-parse", "stash@{0}");
    const result = await verifyParked({ data: parkedPacket([entry("stash-exists", sha.slice(0, 10)), entry("stash-exists", "0000000")]), repoRoot: root, exec: nodeExec });
    expect(result.errors).toEqual(["parked[1] stash-exists probe failed: 0000000 (parked for later)"]);
  }, GIT_TIMEOUT);

  test("worktree-exists resolves its path against the repository root", async () => {
    const { root } = await makeRepo();
    const name = `${basename(root)}-wt`;
    ownTempDir(join(root, "..", name));
    await git(root, "worktree", "add", "-q", "-b", "wt-branch", join("..", name));
    const result = await verifyParked({ data: parkedPacket([entry("worktree-exists", `../${name}`), entry("worktree-exists", "../nowhere")]), repoRoot: root, exec: nodeExec });
    expect(result.errors).toEqual(["parked[1] worktree-exists probe failed: ../nowhere (parked for later)"]);
  }, GIT_TIMEOUT);

  test("worktree-exists fails for a worktree git still lists whose folder is gone or no longer a worktree", async () => {
    const { root } = await makeRepo();
    const path = `${root}-wt`;
    ownTempDir(path);
    await git(root, "worktree", "add", "-q", "-b", "wt-branch", path);
    const probe = async () => (await verifyParked({ data: parkedPacket([entry("worktree-exists", path)]), repoRoot: root, exec: nodeExec })).errors;
    expect(await probe()).toEqual([]);
    rmSync(path, { recursive: true });
    expect(await git(root, "worktree", "list")).toContain("wt-branch");
    expect(await probe()).toEqual([`parked[0] worktree-exists probe failed: ${path} (parked for later)`]);
    mkdirSync(path);
    expect(await probe()).toHaveLength(1);
  }, GIT_TIMEOUT);

  test("worktree-exists fails for the folder of another repository", async () => {
    const { root } = await makeRepo();
    const { root: other } = await makeRepo();
    const result = await verifyParked({ data: parkedPacket([entry("worktree-exists", other)]), repoRoot: root, exec: nodeExec });
    expect(result.errors).toEqual([`parked[0] worktree-exists probe failed: ${other} (parked for later)`]);
  }, GIT_TIMEOUT);

  test("receive mode rejects a packet whose parked entry no longer holds", async () => {
    const { root, head } = await makeRepo();
    const m = parkedPacket([entry("branch-exists", "deleted-meanwhile")]);
    m.repository = { ...(m.repository as Record<string, unknown>), root, head, branch: "main" };
    m.tests = [];
    mkdirSync(join(root, "packets"));
    const packetPath = join(root, "packets", "20260101T000000Z-aaaa.md");
    const text = renderPacket(m);
    writeFileSync(packetPath, text);
    const config = { dir: "packets", receiverChecks: [], trustedProbeCommands: [], wakeConditions: [] };
    const receipt = await validatePacket({ text, packetPath, mode: "receive", repoRoot: root, config, exec: nodeExec });
    expect(receipt.verdict).toBe("REJECTED");
    expect(receipt.errors).toEqual(["parked[0] branch-exists probe failed: deleted-meanwhile (parked for later)"]);
    expect((receipt as { packet_assertions_held?: boolean }).packet_assertions_held).toBe(false);
  }, GIT_TIMEOUT);
});

describe("verifyParked: refs are branch names, matched exactly", () => {
  test("a glob ref is not a branch name: it never matches origin's or the local branches", async () => {
    const { root } = await makeRepo();
    await makeRemote(root);
    const result = await verifyParked({ data: parkedPacket([entry("remote-branch-exists", "*"), entry("branch-exists", "ma*")]), repoRoot: root, exec: nodeExec });
    expect(result.errors).toEqual([
      'parked[0] remote-branch-exists ref "*" is not a valid branch name (parked for later)',
      'parked[1] branch-exists ref "ma*" is not a valid branch name (parked for later)',
    ]);
  }, GIT_TIMEOUT);

  test("remote-branch-exists does not match a longer ref on origin that merely ends with the name", async () => {
    const { root } = await makeRepo();
    await makeRemote(root);
    await git(root, "push", "-q", "origin", "main:refs/heads/x/refs/heads/wip");
    const result = await verifyParked({ data: parkedPacket([entry("remote-branch-exists", "wip")]), repoRoot: root, exec: nodeExec });
    expect(result.errors).toEqual(["parked[0] remote-branch-exists probe failed: wip (parked for later)"]);
  }, GIT_TIMEOUT);
});

describe("verifyParked: a packet cannot make the open reach out", () => {
  test("a worktree path that git does not list is not looked up, even when a link there leads to a real worktree", async () => {
    const { root } = await makeRepo();
    const path = `${root}-wt`;
    const link = `${root}-link`;
    ownTempDir(path);
    ownTempDir(link);
    await git(root, "worktree", "add", "-q", "-b", "wt-branch", path);
    symlinkSync(path, link, "junction");
    const probe = async (ref: string) => (await verifyParked({ data: parkedPacket([entry("worktree-exists", ref)]), repoRoot: root, exec: nodeExec })).errors;
    expect(await probe(link)).toHaveLength(1);
    expect(await probe(path)).toEqual([]);
    expect(await probe(`../${basename(root)}/../${basename(path)}`)).toEqual([]);
  }, GIT_TIMEOUT);

  test("a project without a sessionPacket config never contacts origin for a parked branch", async () => {
    const { root, head } = await makeRepo();
    await makeRemote(root);
    const m = parkedPacket([entry("remote-branch-exists", "main")]);
    m.repository = { ...(m.repository as Record<string, unknown>), root, head, branch: "main" };
    m.claims = [];
    const open = async (declared: boolean) => {
      const calls: string[] = [];
      const config = { dir: "packets", receiverChecks: [], trustedProbeCommands: [], wakeConditions: [] };
      const receipt = await validatePacket({
        text: renderPacket(m), packetPath: "p.md", mode: "receive", repoRoot: root, config: declared ? config : undefined,
        exec: (command, args, options) => (calls.push(args.join(" ")), nodeExec(command, args, options)),
      });
      return { receipt: receipt as { errors: string[]; notes: string[] }, asked: calls.some((call) => call.includes("ls-remote")) };
    };
    const without = await open(false);
    expect(without.asked).toBe(false);
    expect(without.receipt.notes).toEqual([expect.stringContaining("origin was not contacted")]);
    const declared = await open(true);
    expect(declared.asked).toBe(true);
    expect(declared.receipt.errors).toEqual([]);
  }, GIT_TIMEOUT);
});
