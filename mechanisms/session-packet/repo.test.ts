import { describe, expect } from "bun:test";
import { extract } from "./packet";
import { dirPackets, type Exec, identityDrift, isInsideRelative, PACKET_LIMIT, repoIdentity, validateCloseCommit, validateRepository, validateUnclaimedHead } from "./repo";
import { existsSync, mkdirSync, renameSync, rmSync, symlinkSync, truncateSync, writeFileSync } from "node:fs";
import { basename, join } from "node:path";
import { fixture, git, GIT_TIMEOUT, makeRepo, nodeExec, ownTempDir, test } from "./testkit";

async function cleanAt(root: string, head: string) {
  const m = extract(fixture("fixture-clean.md"));
  m.repository = { ...m.repository, root, head, branch: "main" };
  return m;
}

describe("validateRepository (real git repo)", () => {
  test("a packet matching branch, HEAD and its path probe holds", async () => {
    const { root, head } = await makeRepo();
    const result = await validateRepository({ data: await cleanAt(root, head), repoRoot: root, exec: nodeExec });
    expect(result.errors).toEqual([]);
  }, GIT_TIMEOUT);

  test("a stale HEAD is rejected", async () => {
    const { root } = await makeRepo();
    const result = await validateRepository({ data: extract(fixture("fixture-stale.md")), repoRoot: root, exec: nodeExec });
    expect(result.errors.some((e) => e.startsWith("stale HEAD: packet=deadbeef"))).toBe(true);
  }, GIT_TIMEOUT);

  test("branch drift is rejected", async () => {
    const { root, head } = await makeRepo();
    const m = await cleanAt(root, head);
    m.repository.branch = "feature";
    const result = await validateRepository({ data: m, repoRoot: root, exec: nodeExec });
    expect(result.errors).toContain("branch drift: packet=feature current=main");
  }, GIT_TIMEOUT);

  test("a verified path probe for a missing path is rejected", async () => {
    const { root, head } = await makeRepo();
    const m = extract(fixture("fixture-failed-probe.md"));
    m.repository = { ...m.repository, head };
    const result = await validateRepository({ data: m, repoRoot: root, exec: nodeExec });
    expect(result.errors).toEqual(["claim C001 path probe failed: does-not-exist"]);
  }, GIT_TIMEOUT);

  test("a verified commit probe must name a commit in the repository", async () => {
    const { root, head } = await makeRepo();
    const m = await cleanAt(root, head);
    const commitClaim = (id: string, value: string) => ({ id, text: "t", status: "verified", probe: { kind: "commit", value }, evidence: "e" });
    m.claims = [commitClaim("C001", head), commitClaim("C002", "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef")];
    const result = await validateRepository({ data: m, repoRoot: root, exec: nodeExec });
    expect(result.errors).toEqual([expect.stringContaining("claim C002 commit probe failed: deadbeefdeadbeefdeadbeefdeadbeefdeadbeef")]);
  }, GIT_TIMEOUT);

  test("a commit probe must be the commit's own id: a name that can move to another commit proves nothing", async () => {
    const { root, head } = await makeRepo();
    await git(root, "tag", "-a", "v1", "-m", "v1");
    await git(root, "branch", "abcdef0"); // a branch name can look like an id
    const tagObject = await git(root, "rev-parse", "v1");
    const probe = async (value: string) => {
      const m = await cleanAt(root, head);
      m.claims = [{ id: "C001", text: "t", status: "verified", probe: { kind: "commit", value }, evidence: "e" }];
      return (await validateRepository({ data: m, repoRoot: root, exec: nodeExec })).errors;
    };
    for (const value of [head, head.slice(0, 7), head.toUpperCase()]) expect(await probe(value)).toEqual([]);
    for (const value of ["HEAD", "main", "v1", "HEAD~0", "abcdef0", tagObject, head.slice(0, 6), "", `${head}^{commit}`]) {
      expect(await probe(value)).toEqual([expect.stringContaining("claim C001 commit probe failed")]);
    }
  }, GIT_TIMEOUT);

  test("a path probe must stay inside the repository", async () => {
    const { root, head } = await makeRepo();
    const beside = `${root}-beside`;
    ownTempDir(beside);
    mkdirSync(beside);
    mkdirSync(join(root, "sub"));
    writeFileSync(join(root, "..notes"), "x");
    const link = join(beside, "link");
    symlinkSync(root, link, "junction");
    symlinkSync(beside, join(root, "away"), "junction");
    const probe = async (value: string) => {
      const m = await cleanAt(root, head);
      m.claims = [{ id: "C001", text: "t", status: "verified", probe: { kind: "path", value }, evidence: "e" }];
      return (await validateRepository({ data: m, repoRoot: root, exec: nodeExec })).errors.filter((e) => !e.startsWith("status drift"));
    };
    for (const value of ["README.md", "sub", "sub/../README.md", "..notes", join(root, "README.md")]) expect(await probe(value)).toEqual([]);
    // A path outside is refused before anything looks it up, so a link there that leads back in does not count.
    for (const value of ["..", ".", "", `../${basename(beside)}`, "../absent", beside, "away", "away/absent", join(link, "README.md")]) {
      expect(await probe(value)).toEqual([`claim C001 path probe failed: ${value} (it is not inside the repository)`]);
    }
    // What exists and is neither a file nor a folder is no evidence. Windows has its device names in every folder.
    const odd = process.platform === "win32" ? "NUL" : "pipe";
    if (odd === "pipe") expect((await nodeExec("mkfifo", [join(root, odd)], { cwd: root })).code).toBe(0);
    expect(await probe(odd)).toEqual([expect.stringContaining(`claim C001 path probe failed: ${odd}`)]);
  }, GIT_TIMEOUT);

  test("an unverified claim's probe is not run", async () => {
    const { root, head } = await makeRepo();
    const m = await cleanAt(root, head);
    m.claims = [{ id: "C001", text: "t", status: "unverified", probe: { kind: "path", value: "nope" }, evidence: "hearsay" }];
    expect((await validateRepository({ data: m, repoRoot: root, exec: nodeExec })).errors).toEqual([]);
  }, GIT_TIMEOUT);

  describe("command probes", () => {
    const withProbe = async (command: string) => {
      const { root, head } = await makeRepo();
      const m = await cleanAt(root, head);
      m.claims = [{ id: "C001", text: "the suite passes", status: "verified", probe: { kind: "command", value: command }, evidence: "observed" }];
      return { root, m };
    };
    const recording = () => {
      const calls: string[][] = [];
      const exec: Exec = (cmd, args, opts) => {
        calls.push([cmd, ...args]);
        return nodeExec(cmd, args, opts);
      };
      return { calls, exec };
    };

    test("a command that reaches the receiver only through the packet is rejected and never executed", async () => {
      const { root, m } = await withProbe("echo pwned > pwned.txt");
      const { calls, exec } = recording();
      const result = await validateRepository({ data: m, repoRoot: root, exec });
      expect(result.errors.some((e) => e.includes("absent from the trusted config allowlist"))).toBe(true);
      expect(calls.some((c) => c.join(" ").includes("pwned"))).toBe(false);
      expect(existsSync(join(root, "pwned.txt"))).toBe(false);
    }, GIT_TIMEOUT);

    test("an allowlisted command probe that fails is rejected with its exit code", async () => {
      const { root, m } = await withProbe("exit 3");
      const result = await validateRepository({ data: m, repoRoot: root, exec: nodeExec, allowedCommands: ["exit 3"] });
      expect(result.errors).toEqual(["claim C001 command probe failed (exit 3): exit 3"]);
    }, GIT_TIMEOUT);

    test("an allowlisted command probe that passes is noted", async () => {
      const { root, m } = await withProbe("git rev-parse HEAD");
      const result = await validateRepository({ data: m, repoRoot: root, exec: nodeExec, allowedCommands: ["git rev-parse HEAD"] });
      expect(result.errors).toEqual([]);
      expect(result.notes).toEqual(["claim C001 command probe passed: git rev-parse HEAD"]);
    }, GIT_TIMEOUT);
  });

  describe("status_porcelain", () => {
    test("an uncommitted change the packet did not record is status drift", async () => {
      const { root, head } = await makeRepo();
      writeFileSync(join(root, "README.md"), "edited after the close");
      const result = await validateRepository({ data: await cleanAt(root, head), repoRoot: root, exec: nodeExec });
      expect(result.errors).toEqual(["status drift: packet='' current='M README.md'"]);
    }, GIT_TIMEOUT);

    test("files under the packet directory are not drift: the packet cannot record itself", async () => {
      const { root, head } = await makeRepo();
      mkdirSync(join(root, ".pi", "session-packets"), { recursive: true });
      writeFileSync(join(root, ".pi", "session-packets", "p.md"), "x");
      const result = await validateRepository({
        data: await cleanAt(root, head), repoRoot: root, exec: nodeExec, packetDir: ".pi/session-packets",
      });
      expect(result.errors).toEqual([]);
    }, GIT_TIMEOUT);
  });
});

describe("validateCloseCommit", () => {
  test("HEAD without the configured marker is not the close commit", async () => {
    const { root } = await makeRepo("ordinary work, no ritual line");
    const errors = await validateCloseCommit({ closeCommit: { contains: "RITUAL:" }, repoRoot: root, exec: nodeExec });
    expect(errors).toHaveLength(1);
    expect(errors[0]).toContain("HEAD is not the close commit");
  }, GIT_TIMEOUT);

  test("`contains` is a literal substring, not a regex", async () => {
    const { root } = await makeRepo("chore(state): close\n\nRITUAL: retro+1");
    expect(await validateCloseCommit({ closeCommit: { contains: "^RITUAL:" }, repoRoot: root, exec: nodeExec })).toHaveLength(1);
    expect(await validateCloseCommit({ closeCommit: { contains: "RITUAL:" }, repoRoot: root, exec: nodeExec })).toEqual([]);
  }, GIT_TIMEOUT);

  test("no closeCommit configured: the check is off", async () => {
    const { root } = await makeRepo("ordinary");
    expect(await validateCloseCommit({ closeCommit: undefined, repoRoot: root, exec: nodeExec })).toEqual([]);
  }, GIT_TIMEOUT);
});

describe("validateUnclaimedHead", () => {
  const prior = (dir: string, name: string, head: string) => {
    writeFileSync(join(dir, name), `<!-- SESSION-PACKET-V1\n${JSON.stringify({ repository: { head } })}\nSESSION-PACKET-V1 -->\n`);
    return name;
  };
  const setup = async () => {
    const { root, head } = await makeRepo();
    const dir = join(root, "packets");
    mkdirSync(dir);
    const own = join(root, "new-packet.md");
    const check = (packetPath = own) => validateUnclaimedHead({ repoRoot: root, packetDir: "packets", packetPath, exec: nodeExec });
    return { root, head, dir, check };
  };

  test("an empty or missing packet directory lets the first packet through", async () => {
    const { check } = await setup();
    expect(await check()).toEqual([]);
  }, GIT_TIMEOUT);

  test("a HEAD the newest prior packet claims is refused, naming the HEAD and the packet", async () => {
    const { head, dir, check } = await setup();
    const name = prior(dir, "20260101T000000Z-aaaa.md", head);
    const errors = await check();
    expect(errors).toHaveLength(1);
    expect(errors[0]).toContain(`HEAD ${head} is already claimed by prior packet ${name}`);
  }, GIT_TIMEOUT);

  test("stray, non-object and headless files are walked past to the newest real prior", async () => {
    const { head, dir, check } = await setup();
    const name = prior(dir, "20260102T000000Z-bbbb.md", head);
    writeFileSync(join(dir, "README.md"), "no markers here");
    writeFileSync(join(dir, "20260103T000000Z-cccc.md"), "<!-- SESSION-PACKET-V1\n[1, 2]\nSESSION-PACKET-V1 -->\n");
    writeFileSync(join(dir, "20260104T000000Z-dddd.md"), '<!-- SESSION-PACKET-V1\n{"repository": {}}\nSESSION-PACKET-V1 -->\n');
    expect((await check())[0]).toContain(name);
  }, GIT_TIMEOUT);

  test("an older prior claiming HEAD does not refuse once a newer prior claims another HEAD", async () => {
    const { head, dir, check } = await setup();
    prior(dir, "20260101T000000Z-aaaa.md", head);
    prior(dir, "20260102T000000Z-bbbb.md", "0".repeat(40));
    expect(await check()).toEqual([]);
  }, GIT_TIMEOUT);

  test("the packet under validation does not refuse itself", async () => {
    const { head, dir, check } = await setup();
    const own = join(dir, prior(dir, "20260105T000000Z-eeee.md", head));
    expect(await check(own)).toEqual([]);
  }, GIT_TIMEOUT);
});

describe("isInsideRelative", () => {
  test("a child directory whose name starts with two dots is inside", () => {
    expect(isInsideRelative("..foo")).toBe(true);
    expect(isInsideRelative("..foo/packets")).toBe(true);
    expect(isInsideRelative("...")).toBe(true);
  });

  test("the base itself, its parent and anything above are not", () => {
    expect(isInsideRelative("")).toBe(false);
    expect(isInsideRelative("..")).toBe(false);
    expect(isInsideRelative("../x")).toBe(false);
  });
});

const unix = process.platform === "win32" ? test.skip : test;

describe("only regular files are read", () => {
  unix("a tracked file that became a pipe, or whose folder became a link, is a change and is not read", async () => {
    const { root } = await makeRepo();
    mkdirSync(join(root, "sub"));
    writeFileSync(join(root, "sub", "a"), "x");
    await git(root, "add", "sub");
    await git(root, "commit", "-qm", "sub");
    const clean = await repoIdentity(nodeExec, root);
    rmSync(join(root, "README.md"));
    expect((await nodeExec("mkfifo", [join(root, "README.md")], { cwd: root })).code).toBe(0);
    renameSync(join(root, "sub"), join(root, ".git", "sub"));
    symlinkSync(join(root, ".git", "sub"), join(root, "sub"));
    // Git is told not to look at it, so only this module does.
    await git(root, "update-index", "--skip-worktree", "sub/a");
    const now = await repoIdentity(nodeExec, root);
    expect(now[2].get("sub/a")).toBe("deleted");
    expect(identityDrift(clean, now)[0]).toContain("README.md");
  }, GIT_TIMEOUT);

  unix("a stored packet that is a link, too large or dated in the future is never read as one", async () => {
    const { root } = await makeRepo();
    const dir = join(root, "packets");
    mkdirSync(dir);
    writeFileSync(join(dir, "20260101T000000Z-good.md"), "good");
    symlinkSync("/dev/zero", join(dir, "20260102T000000Z-link.md"));
    for (const name of ["99991231T235959Z-late.md", "20261399T000000Z-no.md"]) writeFileSync(join(dir, name), "x");
    writeFileSync(join(dir, "20260103T000000Z-large.md"), "x");
    truncateSync(join(dir, "20260103T000000Z-large.md"), PACKET_LIMIT + 1);
    const notes: string[] = [];
    const [large, good, ...more] = dirPackets(root, dir, notes);
    expect(more).toEqual([]);
    expect(await good!.read()).toBe("good");
    await expect(large!.read()).rejects.toThrow("larger than");
    expect(notes).toEqual([expect.stringContaining("3 stored packet(s) left out, not a regular file or dated in the future")]);
  }, GIT_TIMEOUT);

  test("a packet that another machine's clock dates some hours ahead is still read", async () => {
    const { root } = await makeRepo();
    const name = `${new Date(Date.now() + 14 * 3_600_000).toISOString().replace(/[-:]|\.\d+/g, "")}-ahead.md`;
    writeFileSync(join(root, name), "x");
    expect(dirPackets(root, root).map((packet) => packet.name)).toEqual([name]);
  }, GIT_TIMEOUT);
});
