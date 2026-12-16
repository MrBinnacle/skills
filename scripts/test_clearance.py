"""Offline tests for scripts/clearance.py: trusted obligation code, exact candidate bytes,
issuer identity, the test-merge binding, and issuance end to end against a local Git remote
and a fake GitHub API.

Not covered here: App issuance, the App scope readback against GitHub, and the ruleset's
refusals. Those run live in the disposable lab and are recorded on MRB-309; until the App
receipts exist there, they are pending.
"""

import contextlib
import http.client
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clearance  # noqa: E402
from clearance import DEFAULT_POLICY, decide, identity, materialize, test_merge, unsafe_path  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
POLICY = json.loads(DEFAULT_POLICY.read_text(encoding="utf-8"))
TREE = ["package.json", "scripts", "skills", "mechanisms", ".claude-plugin"]


def copy_tree(dest: Path) -> Path:
    dest.mkdir()
    for name in TREE:
        src = ROOT / name
        (shutil.copytree if src.is_dir() else shutil.copy2)(src, dest / name)
    return dest


def edit_manifest(root: Path, fn):
    p = root / "package.json"
    m = json.loads(p.read_text(encoding="utf-8"))
    fn(m)
    p.write_text(json.dumps(m), encoding="utf-8")


def git(g, *args, input=None):
    return subprocess.run(["git", "-C", str(g), *args], input=input, capture_output=True,
                          check=True).stdout.decode().strip()


def stub_checker(mark: Path) -> str:
    return f"from pathlib import Path\ndef check(root):\n    Path({str(mark)!r}).touch()\n    return []\n"


def decision_cases(t: Path):
    base = copy_tree(t / "base")

    def cand(name, change=None, changed=("README.md",)):
        c = t / name
        shutil.copytree(base, c)
        if change:
            change(c)
        return decide(base, c, list(changed), POLICY)

    yield "intact candidate passes", cand("ok") == []
    r = cand("kw", lambda c: edit_manifest(c, lambda m: m["keywords"].remove("pi-package")), ["package.json"])
    yield "missing pi-package is refused", any("lacks pi-package" in x for x in r)
    r = cand("ext", lambda c: edit_manifest(c, lambda m: m["pi"].pop("extensions")), ["package.json"])
    yield "missing pi.extensions is refused", any("pi.extensions" in x for x in r)
    r = cand("esc", lambda c: edit_manifest(c, lambda m: m["pi"]["skills"].append("../outside")), ["package.json"])
    yield "a manifest path that leaves the package is refused", any("leave the package" in x for x in r)
    r = cand("kwstr", lambda c: edit_manifest(c, lambda m: m.update(keywords="not-pi-package-really")), ["package.json"])
    yield "keywords as a string containing pi-package is refused", any("not a list of strings" in x for x in r)
    r = cand("case", lambda c: edit_manifest(c, lambda m: m["pi"].update(skills=["./SKILLS"])), ["package.json"])
    yield "a manifest path that only matches ignoring case is refused", any("exact name" in x for x in r)

    # The candidate replaces its own checker with an unconditional pass that also leaves a mark.
    mark = t / "candidate-code-ran"
    def cheat(c):
        (c / "scripts/test_pi_manifest.py").write_text(stub_checker(mark))
        edit_manifest(c, lambda m: m["keywords"].remove("pi-package"))
    r = cand("cheat", cheat, ["scripts/test_pi_manifest.py", "package.json"])
    yield "checker swap is refused as self-verification", any("changes its own verification" in x for x in r)
    yield "checker swap does not hide the defect", any("lacks pi-package" in x for x in r)
    yield "the candidate's checker is never executed", not mark.exists()
    r = cand("del", lambda c: (c / "scripts/test_pi_manifest.py").unlink(), ["scripts/test_pi_manifest.py"])
    yield "deleting the checker is refused", any("changes its own verification" in x for x in r)
    for i, rel in enumerate(("SCRIPTS/Test_Pi_Manifest.py", ".GitHub/x.yml", ".github", "scripts")):
        r = cand(f"alias{i}", None, [rel])
        yield f"{rel!r}, an alias or parent of a protected path, is refused", any(rel in x for x in r)
    for i, rel in enumerate(("scripts/validate_scoreboard.py", "scripts/clearance.py", "scripts/clearance-policy.json",
                            "scripts/clearance-setup.ps1", "scripts/clearance-app.html")):
        r = cand(f"prot{i}", None, [rel])
        yield f"changing {rel} is refused", any(rel in x for x in r)
    r = cand("wf", None, [".github/workflows/x.yml"])
    yield "adding a workflow is refused", any(".github/workflows/x.yml" in x for x in r)
    nobase = t / "nobase"
    shutil.copytree(base, nobase)
    (nobase / "scripts/test_pi_manifest.py").unlink()
    r = decide(nobase, base, ["README.md"], POLICY)
    yield "absent obligation code is refused", any("absent from the issuer" in x for x in r)
    r = cand("crash", lambda c: (c / "package.json").write_text("{"), ["package.json"])
    yield "a crashing obligation is refused", any("did not complete" in x for x in r)
    r = decide(base, base, [], {**POLICY, "obligations": []})
    yield "a policy with no obligations is refused", r == ["policy names no obligations"]


def tree_cases(t: Path):
    g = t / "repo.git"
    subprocess.run(["git", "init", "-q", "--bare", str(g)], check=True)
    blob = lambda data: git(g, "hash-object", "-w", "--stdin", input=data)  # noqa: E731
    attrs = blob(b"ignored.txt export-ignore\nsubst.txt export-subst\n")
    ignored, subst = blob(b"still here\r\n"), blob(b"$Format:%H$\n")

    def commit(lines):
        tree = git(g, "mktree", "--missing", input="".join(lines).encode())
        return git(g, "commit-tree", tree, "-m", "x")

    sub = git(g, "mktree", input=f"100644 blob {ignored}\tinner.txt\n".encode())
    good = commit([f"100644 blob {attrs}\t.gitattributes\n", f"100644 blob {ignored}\tignored.txt\n",
                   f"100755 blob {subst}\tsubst.txt\n", f"040000 tree {sub}\tdir\n"])
    out = t / "good"
    r = materialize(g, good, out)
    yield "a plain tree is written", r == []
    yield "export-ignore does not drop a file", (out / "ignored.txt").read_bytes() == b"still here\r\n"
    yield "export-subst does not rewrite a file", (out / "subst.txt").read_bytes() == b"$Format:%H$\n"
    yield "nested blobs are written", (out / "dir/inner.txt").read_bytes() == b"still here\r\n"

    hostile = {
        "a symlink": f"120000 blob {blob(b'../../outside')}\tlink\n",
        "a submodule": f"160000 commit {'1' * 40}\tsub\n",
        "a '..' path": f"100644 blob {ignored}\t..\n",
        "a .git component": f"100644 blob {ignored}\t.GIT\n",
        "a reserved device name": f"100644 blob {ignored}\tcon.txt\n",
        "a stream-name colon": f"100644 blob {ignored}\tx:y\n",
        "a trailing dot": f"100644 blob {ignored}\tx.\n",
        "a short-name alias": f"100644 blob {ignored}\tSKILLS~1\n",
    }
    for i, (name, line) in enumerate(hostile.items()):
        try:
            c = commit([line])
        except subprocess.CalledProcessError as e:
            yield f"{name}: fixture could not be built ({e.stderr!r})", False
            continue
        r = materialize(g, c, t / f"hostile{i}")
        yield f"{name} is refused", len(r) == 1 and "unsupported tree entry" in r[0]
    empty = git(g, "mktree", input=b"")
    r = materialize(g, commit([f"040000 tree {empty}\tvoid\n"]), t / "void")
    yield "an empty directory is refused", any("empty directory" in x for x in r)
    saved = clearance.MAX_BYTES
    clearance.MAX_BYTES = 5
    r = materialize(g, good, t / "big")
    clearance.MAX_BYTES = saved
    yield "a tree over the byte limit is refused before writing", \
        any("too large" in x for x in r) and not (t / "big").exists()
    for name in ("COM\u00b9", "conin$", "CONOUT$.txt", "PROGRA~1", "a/LPT\u00b3.log"):
        yield f"{name!r} is refused by name", unsafe_path(name) is not None
    yield "an ordinary path is accepted", unsafe_path("skills/meta/x/SKILL.md") is None
    r = materialize(g, commit([f"100644 blob {ignored}\tA\n", f"100644 blob {ignored}\ta\n"]), t / "fold")
    yield "names that fold together are refused", any("folds onto" in x for x in r)
    yield "a refused tree writes nothing", not (t / "fold").exists()


def identity_cases(t: Path):
    root = t / "id"
    (root / "scripts").mkdir(parents=True)
    for rel in ("scripts/test_pi_manifest.py", "scripts/validate_scoreboard.py"):
        shutil.copy2(ROOT / rel, root / rel)
    pol = root / "policy.json"
    pol.write_bytes(DEFAULT_POLICY.read_bytes())
    _, id1, ctx1, _ = identity(pol, root)
    pol.write_text(json.dumps({**POLICY, "protected": []}), encoding="utf-8")
    _, id2, ctx2, _ = identity(pol, root)
    yield "the context names the issuer identity", ctx1 == f"{POLICY['context']}/{id1}"
    yield "a policy change rotates the context", ctx1 != ctx2
    pol.write_bytes(DEFAULT_POLICY.read_bytes())
    with open(root / "scripts/validate_scoreboard.py", "a", encoding="utf-8") as f:
        f.write("\n# weakened\n")
    yield "a trusted-code change rotates the context", identity(pol, root)[1] != id1
    pol.write_text(json.dumps({**POLICY, "trusted": ["../outside.py"]}), encoding="utf-8")
    try:
        identity(pol, root)
        yield "a trusted path outside scripts/ is refused", False
    except ValueError:
        yield "a trusted path outside scripts/ is refused", True


def merge_cases():
    B, H, T, M = "b" * 40, "h" * 40, "t" * 40, "m" * 40
    pr = {"mergeable": True, "merge_commit_sha": M}

    def tm(parents=(B, H), tree=T, p=pr, ref=M):
        return test_merge(p, ref, lambda sha: (list(parents), tree), B, H, T)

    yield "a test merge of [base, head] with the verified tree passes", tm() == []
    yield "other parents are refused", any("parents" in x for x in tm(parents=(H, B)))
    yield "another tree is refused", any("tree" in x for x in tm(tree="u" * 40))
    yield "no test merge is refused", any("no clean" in x for x in tm(p={**pr, "mergeable": None}))
    yield "a moved test merge ref is refused", any("moved" in x for x in tm(ref="x" * 40))


class FakeApi:
    """GitHub as the issuer sees it: one pull request, and a record of posted statuses."""

    def __init__(self, pr, base, behind=0, truncated=False):
        self.pr, self.posted, self.principal, self.login = pr, [], "fake", "fake"
        self.compare = {"behind_by": behind, "merge_base_commit": {"sha": base}}
        self.tree = {"tree": [{"type": "blob", "size": 1}], "truncated": truncated}
        self.on_statuses = lambda: None

    def __call__(self, method, path, body=None):
        if method == "POST":
            self.posted.append(body)
            return {}
        if "/statuses" in path:
            self.on_statuses()
            return []
        if "/compare/" in path:
            return self.compare
        if "/git/trees/" in path:
            return self.tree
        return self.pr

    def pages(self, path):
        return [self.pr]


class MergeApi(FakeApi):
    """GitHub during `merge`: the merge call lands but its response is cut off."""

    def __init__(self, pr, base, tree, error):
        super().__init__(pr, base)
        self.tree_sha, self.error, self.merged = tree, error, False

    def __call__(self, method, path, body=None):
        if method == "PUT":
            self.merged = True
            raise self.error
        if "/commits/" in path:
            return {"parents": [{"sha": self.compare["merge_base_commit"]["sha"]}, {"sha": self.pr["head"]["sha"]}],
                    "commit": {"tree": {"sha": self.tree_sha}}}
        if self.merged:
            return {**self.pr, "state": "closed", "merged": True, "merge_commit_sha": "m" * 40}
        return super().__call__(method, path, body)


def merge_readback_cases(t: Path, receipt):
    """`merge` reads back after a response it cannot trust, whatever exception carries it."""
    path = t / "cleared.json"
    path.write_text(json.dumps(receipt), encoding="utf-8")
    saved = clearance.gh_api
    try:
        for name, err in (("an IncompleteRead", http.client.IncompleteRead(b"")),
                          ("a reset connection", ConnectionResetError())):
            api = MergeApi({"state": "open", "head": {"sha": receipt["head"], "repo": {"full_name": "o/r"}},
                            "base": {"ref": "main"}, "mergeable": True, "merge_commit_sha": "x" * 40},
                           receipt["base"], receipt["tree"], err)
            clearance.gh_api = lambda api=api: api
            out, errs = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(errs):
                try:
                    rc = clearance.main(["merge", "--repo", "o/r", "--pr", str(receipt["pr"]),
                                         "--receipt", str(path)])
                except Exception as e:  # noqa: BLE001 - the failure under test
                    rc = repr(e)
            yield f"merge reads back after {name} on the merge call", \
                rc == 0 and "ambiguous" in errs.getvalue() and '"matches_receipt": true' in out.getvalue()
    finally:
        clearance.gh_api = saved


def exit_code_cases():
    """`issue` reports an operational failure as 2, whatever else happened in the batch."""
    saved_gh, saved_one = clearance.gh_api, clearance.issue_one

    class Listing(FakeApi):
        def __init__(self, prs):
            self.principal, self.prs = "gh:t", prs

        def pages(self, path):
            if self.prs is None:
                raise clearance.ApiError(502, "bad gateway")
            return [{"number": n} for n in self.prs]

    def one(results):
        def f(api, repo, n, policy, args, state):
            if results[n] == "boom":
                raise RuntimeError("evaluation failed")
            return {"result": results[n]}
        return f
    args = type("A", (), {"repo": "o/r", "all": True, "pr": None, "issuer": "gh", "receipts": None})()
    saved_exe = sys.executable
    try:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "m.py").write_text("def f(c): return []\n", encoding="utf-8")
            sys.executable = str(Path(d) / "no-such-python.exe")
            try:
                clearance.run_obligation(Path(d), Path(d), {"name": "o", "module": "m.py", "function": "f"})
                raised = False
            except OSError:
                raised = True
            sys.executable = saved_exe
            yield "an obligation interpreter that cannot start is an operational failure, not a refusal", raised
            blocker = Path(d) / "receipts-is-a-file"
            blocker.write_text("x", encoding="utf-8")
            clearance.gh_api = lambda: Listing([])
            fileargs = type("A", (), {**vars(args.__class__), "receipts": str(blocker)})()
            with contextlib.redirect_stderr(io.StringIO()):
                yield "issue exits 2 when its receipts directory cannot be created", clearance.issue(fileargs) == 2
        for name, prs, results, want in (
                ("a failed pull-request listing", None, {}, 2),
                ("a moved pull request and an evaluation error", [1, 2], {1: "moved", 2: "boom"}, 2),
                ("a refusal and a moved pull request", [1, 2], {1: "fail", 2: "moved"}, 1),
                ("only moved pull requests", [1], {1: "moved"}, 3),
                ("only cleared pull requests", [1, 2], {1: "pass", 2: "pass"}, 0)):
            clearance.gh_api = lambda prs=prs: Listing(prs)
            clearance.issue_one = one(results)
            with contextlib.redirect_stderr(io.StringIO()):
                got = clearance.issue(args)
            yield f"issue exits {want} after {name}", got == want
    finally:
        sys.executable = saved_exe
        clearance.gh_api, clearance.issue_one = saved_gh, saved_one


def signing_cases(t: Path):
    """The App JWT signature: RS256 in the standard library, checked against OpenSSL."""
    openssl = shutil.which("openssl")
    if not openssl:
        yield "openssl is available to cross-check RS256 (Git for Windows ships one)", False
        return
    msg = b"header.body"
    (t / "msg").write_bytes(msg)
    for form, gen in (("PKCS#1", ["genrsa", "-traditional", "-out"]), ("PKCS#8", ["genpkey", "-algorithm", "RSA", "-out"])):
        key = t / f"k{form[-1]}.pem"
        subprocess.run([openssl, *gen, str(key)], check=True, capture_output=True)
        pem = key.read_text(encoding="ascii")
        (t / "sig").write_bytes(clearance.rs256(msg, clearance.rsa_key(pem)))
        (t / "pub.pem").write_bytes(subprocess.run([openssl, "pkey", "-in", str(key), "-pubout"],
                                                   check=True, capture_output=True).stdout)
        ok = subprocess.run([openssl, "dgst", "-sha256", "-verify", str(t / "pub.pem"), "-signature",
                             str(t / "sig"), str(t / "msg")], capture_output=True).returncode == 0
        yield f"an RS256 signature with a {form} key verifies under OpenSSL", ok
        n, e, d = clearance.rsa_key(pem)
        try:
            clearance.rs256(msg, (n, e, d + 2))
            refused = False
        except ValueError:
            refused = True
        yield f"a corrupt {form} key is refused before signing", refused


def setup_cases():
    """scripts/test_clearance_setup.ps1: the elevated installer's loader and checks, unelevated."""
    if os.name != "nt":
        print("SKIP the Windows setup harness (not Windows; this is not a pass)")
        return
    ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    r = subprocess.run([str(ps), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(Path(__file__).with_name("test_clearance_setup.ps1")), "-Git", shutil.which("git")],
                       capture_output=True, text=True, timeout=600)
    lines = [x for x in r.stdout.splitlines() if x.startswith(("PASS ", "FAIL "))]
    for x in lines:
        yield "setup: " + x[5:], x.startswith("PASS ")
    yield "setup: the harness ran to completion", r.returncode == 0 and len(lines) >= 40


def issuance_cases(t: Path):
    """issue_one end to end: real Git objects in a local remote, a fake API, the real ROOT."""
    remote = t / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    work = copy_tree(t / "work")
    w = lambda *a: git(work, *a)  # noqa: E731
    w("init", "-q", "-b", "main")
    w("add", "-A")
    w("commit", "-q", "-m", "base")
    base = w("rev-parse", "HEAD")
    w("push", "-q", str(remote), "main")
    mark = t / "e2e-candidate-code-ran"

    def candidate(n, change, merge_tree=None):
        w("checkout", "-q", "-B", f"c{n}", base)
        change(work)
        w("add", "-A")
        w("commit", "-q", "-m", f"c{n}")
        head = w("rev-parse", "HEAD")
        merge = w("commit-tree", merge_tree or w("rev-parse", "HEAD^{tree}"), "-p", base, "-p", head, "-m", "m")
        w("push", "-q", "-f", str(remote), f"{head}:refs/heads/c{n}", f"{merge}:refs/pull/{n}/merge")
        return head, merge

    def issue(n, head, merge, base_ref="main", behind=0, truncated=False, on_statuses=None):
        api = FakeApi({"state": "open", "head": {"sha": head, "repo": {"full_name": "o/r"}},
                       "base": {"ref": base_ref}, "mergeable": True, "merge_commit_sha": merge},
                      base, behind, truncated)
        if on_statuses:
            api.on_statuses = lambda: on_statuses(api)
        clearance.ANON = api
        args = type("A", (), {"dry_run": False, "receipts": None})()
        with contextlib.redirect_stdout(io.StringIO()):
            return clearance.issue_one(api, "o/r", n, DEFAULT_POLICY, args), api.posted

    saved, saved_anon, clearance.REMOTE = clearance.REMOTE, clearance.ANON, str(remote)
    try:
        context = identity(DEFAULT_POLICY)[2]
        h, m = candidate(1, lambda c: (c / "README.md").write_text("ok\n"))
        r, posted = issue(1, h, m)
        yield "e2e: a legit candidate gets success under the identity context", \
            r["result"] == "pass" and posted == [{"state": "success", "context": context,
                                                 "description": "pass: all obligations passed"}]
        cleared = {**r, "issued": True}
        r, posted = issue(1, h, m, on_statuses=lambda api: api.pr.update(merge_commit_sha="f" * 40))
        yield "e2e: a pull request that moves during the status lookup gets no status", \
            r["result"] == "moved" and posted == []
        yield from merge_readback_cases(t, cleared)

        def cheat(c):
            (c / "scripts/test_pi_manifest.py").write_text(stub_checker(mark))
            (c / ".github").mkdir(exist_ok=True)
            (c / ".github/x.yml").write_text("on: push\n")
        h, m = candidate(2, cheat)
        r, posted = issue(2, h, m)
        yield "e2e: checker and workflow changes are found in the real diff and refused", \
            [p["state"] for p in posted] == ["failure"] and \
            {"changes its own verification: .github/x.yml",
             "changes its own verification: scripts/test_pi_manifest.py"} <= set(r["reasons"])
        yield "e2e: the candidate's checker never runs", not mark.exists()
        h, m = candidate(3, lambda c: (c / "scripts/clearance-policy.json").write_text("{}"))
        r, posted = issue(3, h, m)
        yield "e2e: a change to the issuer's policy is refused", \
            any("clearance-policy.json" in x for x in r["reasons"]) and posted[0]["state"] == "failure"
        h, m = candidate(4, lambda c: (c / "README.md").write_text("other base\n"))
        r, posted = issue(4, h, m, base_ref="release")
        yield "e2e: a pull request outside the policy gets no status", r["result"] == "ineligible" and posted == []
        empty_tree = git(remote, "mktree", input=b"")
        h, m = candidate(5, lambda c: (c / "README.md").write_text("five\n"), merge_tree=empty_tree)
        r, posted = issue(5, h, m, truncated=True)
        yield "e2e: a tree GitHub truncates is refused before download", \
            any("too large" in x for x in r["reasons"]) and posted[0]["state"] == "failure"
        r, posted = issue(5, h, m, behind=1)
        yield "e2e: a head behind the base tip is refused", \
            any("does not contain the current base tip" in x for x in r["reasons"])
        r, posted = issue(5, h, m)
        yield "e2e: a test merge with another tree is refused", \
            any("test merge tree" in x for x in r["reasons"]) and posted[0]["state"] == "failure"
    finally:
        clearance.REMOTE, clearance.ANON = saved, saved_anon


def obligation_protocol_cases(t: Path):
    root = t / "proto"
    (root / "scripts").mkdir(parents=True)
    (root / "scripts/empty.py").write_text("def check(root):\n    return ''\n")
    pol = {**POLICY, "obligations": [{"name": "e", "module": "scripts/empty.py", "function": "check"}],
           "trusted": []}
    yield "an obligation that returns a non-list is refused", \
        any("did not complete" in x for x in decide(root, root, [], pol))
    (root / "scripts/exits.py").write_text("import sys\ndef check(root):\n    print('[]')\n    sys.exit(0)\n")
    pol2 = {**pol, "obligations": [{"name": "x", "module": "scripts/exits.py", "function": "check"}]}
    yield "an obligation that exits 0 early with a list-shaped line is refused", \
        any("without returning" in x for x in decide(root, root, [], pol2))
    pol3 = {**pol2, "trusted": ["scripts/missing_helper.py"]}
    yield "a trusted helper absent from the issuer checkout is refused", \
        any("missing_helper.py is absent" in x for x in decide(root, root, [], pol3))
    (root / "scripts/sibling.py").write_text("OK = True\n")
    (root / "scripts/imp.py").write_text("import sibling\ndef check(root):\n    return []\n")
    pol = {**pol, "obligations": [{"name": "i", "module": "scripts/imp.py", "function": "check"}]}
    yield "an unhashed sibling module cannot be imported", \
        any("did not complete" in x for x in decide(root, root, [], pol))


def main() -> int:
    os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                      GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
                      GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    failed = 0
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        for name, ok in [*decision_cases(t), *tree_cases(t), *identity_cases(t), *merge_cases(),
                         *issuance_cases(t), *obligation_protocol_cases(t),
                         *signing_cases(t), *exit_code_cases(), *setup_cases()]:
            print(("PASS " if ok else "FAIL ") + name)
            failed += not ok
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
