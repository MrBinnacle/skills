"""Offline tests for scripts/clearance.py: trusted obligation code, exact candidate bytes,
issuer identity, and the test-merge binding.

The GitHub half (App issuance, ruleset refusal, merge readback) is exercised live in the
disposable lab; see MRB-309 for those receipts.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from clearance import DEFAULT_POLICY, decide, identity, materialize, test_merge  # noqa: E402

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

    # The candidate replaces its own checker with an unconditional pass that also leaves a mark.
    mark = t / "candidate-code-ran"
    def cheat(c):
        (c / "scripts/test_pi_manifest.py").write_text(
            f"from pathlib import Path\ndef check(root):\n    Path({str(mark)!r}).touch()\n    return []\n")
        edit_manifest(c, lambda m: m["keywords"].remove("pi-package"))
    r = cand("cheat", cheat, ["scripts/test_pi_manifest.py", "package.json"])
    yield "checker swap is refused as self-verification", any("changes its own verification" in x for x in r)
    yield "checker swap does not hide the defect", any("lacks pi-package" in x for x in r)
    yield "the candidate's checker is never executed", not mark.exists()
    r = cand("del", lambda c: (c / "scripts/test_pi_manifest.py").unlink(), ["scripts/test_pi_manifest.py"])
    yield "deleting the checker is refused", any("changes its own verification" in x for x in r)
    r = cand("help", None, ["scripts/validate_scoreboard.py"])
    yield "changing a trusted helper is refused", any("validate_scoreboard.py" in x for x in r)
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
    }
    for name, line in hostile.items():
        try:
            c = commit([line])
        except subprocess.CalledProcessError:
            yield f"{name} cannot even be built here (git refused it)", True
            continue
        r = materialize(g, c, t / f"h{len(name)}{name[2:5]}")
        yield f"{name} is refused", len(r) == 1 and "unsupported tree entry" in r[0]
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


def merge_cases():
    B, H, T = "b" * 40, "h" * 40, "t" * 40

    def fake(parents, tree, mergeable=True, head=H):
        pulls = {"mergeable": mergeable, "merge_commit_sha": "m" * 40, "head": {"sha": head}}
        commit = {"parents": [{"sha": s} for s in parents], "commit": {"tree": {"sha": tree}}}
        return lambda path: commit if "/commits/" in path else pulls

    yield "a test merge of [base, head] with the verified tree passes", \
        test_merge(fake([B, H], T), "o/r", 1, B, H, T, tries=1, wait=0) == []
    yield "other parents are refused", \
        any("parents" in x for x in test_merge(fake([H, B], T), "o/r", 1, B, H, T, tries=1, wait=0))
    yield "another tree is refused", \
        any("tree" in x for x in test_merge(fake([B, H], "u" * 40), "o/r", 1, B, H, T, tries=1, wait=0))
    yield "no test merge is refused", \
        any("no clean" in x for x in test_merge(fake([B, H], T, None), "o/r", 1, B, H, T, tries=1, wait=0))
    yield "a moved head is refused", \
        any("moved" in x for x in test_merge(fake([B, H], T, head="x" * 40), "o/r", 1, B, H, T, tries=1, wait=0))


def main() -> int:
    failed = 0
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        for name, ok in [*decision_cases(t), *tree_cases(t), *identity_cases(t), *merge_cases()]:
            print(("PASS " if ok else "FAIL ") + name)
            failed += not ok
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
