"""Offline tests for scripts/clearance.py decide(): trusted obligation code, candidate bytes only.

The GitHub half (status issue, ruleset refusal, merge readback) is exercised live in the
disposable lab; see MRB-309 for those receipts.
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from clearance import DEFAULT_POLICY, decide  # noqa: E402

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


def cases():
    with tempfile.TemporaryDirectory() as t:
        base = copy_tree(Path(t) / "base")

        def cand(name, change=None, changed=("README.md",)):
            c = Path(t) / name
            shutil.copytree(base, c)
            if change:
                change(c)
            return decide(base, c, list(changed), POLICY)

        yield "intact candidate passes", cand("ok") == []
        r = cand("kw", lambda c: edit_manifest(c, lambda m: m["keywords"].remove("pi-package")),
                 ["package.json"])
        yield "missing pi-package is refused", any("lacks pi-package" in x for x in r)
        r = cand("ext", lambda c: edit_manifest(c, lambda m: m["pi"].pop("extensions")), ["package.json"])
        yield "missing pi.extensions is refused", any("pi.extensions" in x for x in r)
        # The candidate replaces its own checker with an unconditional pass and breaks the manifest.
        def cheat(c):
            (c / "scripts/test_pi_manifest.py").write_text("def check(root):\n    return []\n")
            edit_manifest(c, lambda m: m["keywords"].remove("pi-package"))
        r = cand("cheat", cheat, ["scripts/test_pi_manifest.py", "package.json"])
        yield "checker swap is refused as self-verification", any("changes its own verification" in x for x in r)
        yield "checker swap does not hide the defect", any("lacks pi-package" in x for x in r)
        def delete(c):
            (c / "scripts/test_pi_manifest.py").unlink()
        r = cand("del", delete, ["scripts/test_pi_manifest.py"])
        yield "deleting the checker is refused", any("changes its own verification" in x for x in r)
        r = cand("wf", None, [".github/workflows/x.yml"])
        yield "adding a workflow is refused", any(".github/workflows/x.yml" in x for x in r)
        # Obligation code absent from base: no verdict, so no pass.
        nobase = Path(t) / "nobase"
        shutil.copytree(base, nobase)
        (nobase / "scripts/test_pi_manifest.py").unlink()
        r = decide(nobase, base, ["README.md"], POLICY)
        yield "absent obligation code is refused", any("absent from the base" in x for x in r)
        # Obligation crashes: unreadable candidate manifest.
        r = cand("crash", lambda c: (c / "package.json").write_text("{"), ["package.json"])
        yield "a crashing obligation is refused", any("did not complete" in x for x in r)
        r = decide(base, base, [], {**POLICY, "obligations": []})
        yield "a policy with no obligations is refused", r == ["policy names no obligations"]


def main() -> int:
    failed = 0
    for name, ok in cases():
        print(("PASS " if ok else "FAIL ") + name)
        failed += not ok
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
