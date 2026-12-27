#!/usr/bin/env python3
"""Suite for scripts/check_release_public.py.

Each case feeds the check a fake git and gh, so no network is used. The states it must
tell apart:

  - everything public carries the release: green;
  - the tag is missing, or names a commit off main: red;
  - package.json at the tag's commit holds another version, or cannot be read: red;
  - a v* tag has no GitHub Release, or only a draft: red, one gap per tag;
  - another release is marked Latest: red;
  - the newest Pages run is before the last commit pages.yml deploys on, or it failed: red;
  - a Pages run at a later commit, such as a manual run, deploys the site: green;
  - a repository with nothing pages.yml deploys: green;
  - a change to another path pages.yml deploys, such as the favicon, is not yet deployed: red;
  - an annotated tag is read by the commit it peels to;
  - GitHub serves assets/social-preview.png as the social preview: green;
  - it serves other bytes, or a generated preview: red, naming the upload as the fix;
  - the served image cannot be downloaded: red, not a traceback;
  - PAGES_PATHS covers every file pages.yml's cp lines publish, and names nothing else;
  - pages.yml starts only by hand (workflow_dispatch), so a merge to main never publishes the site;
  - the newest Pi install receipt tested the README's Pi pin: green; another pin, or no receipt: red;
    a README with no Pi command: green;
  - that receipt also states a pass: green; it states any failure, or no clear result: red.

Run directly:  python scripts/test_check_release_public.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_release_public import PAGES_PATHS, PREVIEW, ROOT, check, pi_receipt_gaps  # noqa: E402

OURS = PREVIEW.read_bytes()
QUERY = 'query={repository(owner:"MrBinnacle",name:"skills"){openGraphImageUrl usesCustomOpenGraphImage}}'

GOOD = {
    "tags": "aaa\trefs/tags/v1.0.0\nbbb\trefs/tags/v1.1.0",
    "releases": [{"tagName": "v1.0.0", "isDraft": False, "isLatest": False},
                 {"tagName": "v1.1.0", "isDraft": False, "isLatest": True}],
    "on_main": {"aaa", "bbb", "ppp"},
    "package": {"aaa": '{"version": "1.0.0"}', "bbb": '{"version": "1.1.0"}'},
    "site": "sss",
    "favicon": "",
    "pages": [{"headSha": "sss", "conclusion": "success"}],
    "after": {("sss", "sss"), ("sss", "later")},
    "custom": True,
    "served": OURS,
}


def fake(state: dict):
    def run(cmd: list[str]) -> str:
        if cmd[:2] == ["git", "ls-remote"]:
            return state["tags"]
        if cmd[:2] == ["git", "merge-base"]:
            if cmd[4] == "origin/main" and cmd[3] in state["on_main"]:
                return ""
            if cmd[4] != "origin/main" and (cmd[3], cmd[4]) in state["after"]:
                return ""
            raise RuntimeError("not an ancestor")
        if cmd[:2] == ["git", "show"]:
            sha, _, path = cmd[2].partition(":")
            if path != "package.json" or sha not in state["package"]:
                raise RuntimeError(f"git show {cmd[2]} failed: bad object")
            return state["package"][sha]
        if cmd[:3] == ["gh", "release", "list"]:
            return json.dumps(state["releases"])
        if cmd[:2] == ["git", "log"]:
            # The newest commit among the paths asked about; "favicon" is newer than "site".
            return state["favicon"] if "assets/favicon.svg" in cmd and state["favicon"] else state["site"]
        if cmd[:3] == ["gh", "run", "list"]:
            return json.dumps(state["pages"])
        if cmd[:3] == ["gh", "api", "graphql"]:
            assert cmd[-1] == QUERY, cmd[-1]  # this repository, both fields
            return json.dumps({"data": {"repository": {
                "openGraphImageUrl": "https://og.example/img", "usesCustomOpenGraphImage": state["custom"]}}})
        raise AssertionError(f"unexpected command {cmd}")
    return run


def make_root(readme: str, receipts: dict[str, str]) -> Path:
    """A repository root holding only a README and the named receipt files."""
    root = Path(tempfile.mkdtemp())
    (root / "README.md").write_text(readme, encoding="utf-8")
    (root / "docs" / "product" / "receipts").mkdir(parents=True)
    for name, text in receipts.items():
        (root / "docs" / "product" / "receipts" / name).write_text(text, encoding="utf-8")
    return root


def listed_backwards(root: Path) -> list[str]:
    """Run the check while the disk lists files in reverse name order, as ext4 may."""
    real = Path.glob
    Path.glob = lambda self, pattern: reversed(sorted(real(self, pattern)))
    try:
        return gaps(root=root)
    finally:
        Path.glob = real


def gaps(root: Path | None = None, **change) -> list[str]:
    state = {**GOOD, **change}

    def get(url: str) -> bytes:
        assert url == "https://og.example/img", url  # the address GitHub reported
        if state["served"] is None:
            raise OSError("timed out")
        return state["served"]
    return check("1.1.0", fake(state), get, root or make_root("Install in Claude Code only.", {}))


README_PI = "Run it:\n\n    pi install git:github.com/MrBinnacle/skills@v1.1.0\n"
RECEIPT_OLD = "The README command: `pi install git:github.com/MrBinnacle/skills@v1.0.0`. Exit code 0."
RECEIPT_NEW = "The README command: `pi install git:github.com/MrBinnacle/skills@v1.1.0`. Exit code 0."
PI_FIX = ("run the Pi install receipt at v1.1.0 and save it as docs/product/receipts/<date>-pi-install.md "
          "(see the newest receipt for the steps). Name only that pin, and give the result on a line of its own: "
          "`Result: PASS`, or `Result: FAIL` if any step failed.")


def judged(result: str) -> list[str]:
    """The gaps for a receipt at the README's pin that records `result`."""
    return pi_receipt_gaps(README_PI, ["Ran `pi install git:github.com/MrBinnacle/skills@v1.1.0`.\n" + result])


PASSING = [
    "Exit code 0.", "Exit code 0; PASS", "Result: PASS", "**PASS**", "Result: **PASS**", "- Install: passed",
    "| install | PASS |", "| Step | Result | Notes |\n|---|---|---|\n| install | PASS | 14 cards |",
    "exit_code=0", "rc=0", "Exit status: 0", "Install: PASS (14 cards)\nLoad skills: PASS",
    # The wording of the installs recorded in docs/product/runtime-delivery-matrix.md.
    "It exited 0 and checked out `82d7cc2`, the v4.2.1 release. Pi's loader, run without a model, found all 14 "
    "cards with no errors or diagnostics. `pi remove` then left `No packages installed.` and no checkout. "
    "Linux and macOS were not run.",
    # Prose that names failure without reporting one.
    "Exit code 0. There were no failures.", "Exit code 0. 14 passed, 0 failed.", "Result: PASS\nFailures: 0",
    "Result: PASS\nNo extension failures, and nothing failed.", "Result: PASS\nIt did not fail.",
    "Result: PASS\nPASS: 14, FAIL: 0", "The install ran with no\nfailures.\nResult: PASS",
    "Not run on Linux or macOS.\nResult: PASS", "Result: PASS (Linux was not run)",
]
FAILING = [
    "Result: FAIL", "**FAIL**", "| install | FAIL |", "Exit code: 1", "Exit code 1; FAIL", "It exited with code 128.",
    "Install: PASS\nLoad skills: FAIL", "Load skills: FAIL\nInstall: PASS", "Exit code 0\nFAIL", "Exit code 0 FAIL",
    "Exit code 0; PASS\nExit code 1", "Result: PASS\nrc=-1", "Result: PASS\nExit\ncode 2",
    "Result: PASS\nThe install failed.", "Result: PASS\n3 failures, 0 skipped", "Result: PASS\n10 failed",
    "Result: PASS\nFailures: 10", "Result: PASS\nLoad: FAIL: 0 cards", "Result: PASS\nv1.1.0 FAIL",
    "Result: PASS\nNo cards were loaded. FAIL", "Result: PASS\nNo card loaded FAIL",
    "Result: NOT RUN", "Exit code 0.\nLoad skills: NOT RUN", "Exit code 0.\nLoad skills: skipped", "Exit code 0.\nBLOCKED",
    "Exit code 0.\nResult: hung after the clone", "Exit code 0.\nThe load step did not PASS.",
    "Exit code 0.\nerror: could not read package.json", "Exit code 0.\nLoad: \u274c",
    "Exit code 0.\nExit code: unknown", "Exit code 0.\nIt ended with a non-zero exit.",
]
UNKNOWN = [
    "", "It installed 14 cards.", "COMPASS", "BYPASS: PASSWORD", "The install should PASS.", "Expected result: PASS",
    "Expected exit code 0.", "Expected:\nexit code 0", "It did not exit 0.", "It did not\nexit 0.", "Exit code 0/1", "Exit code 0.5",
    "- [ ] PASS", "- [ ] Exit code 0", "<!-- Result: PASS -->", "<!-- Exit code 0 -->", "~~PASS~~", "PASS rate unknown", "`pi remove` exited 0.",
]


def wrong(results: list[str], *needles: str) -> list[str]:
    """The results whose gaps are not one gap per needle."""
    return [f"{r!r} -> {judged(r)}" for r in results
            if len(judged(r)) != len(needles) or not all(n in g for n, g in zip(needles, judged(r)))]


def by_default() -> list[str]:
    """check() with no root must read this repository, the same as check() given ROOT."""
    get = lambda url: GOOD["served"]
    same = check("1.1.0", fake(dict(GOOD)), get) == check("1.1.0", fake(dict(GOOD)), get, ROOT)
    return [] if same else ["check() without a root reads another tree"]


def path_drift() -> list[str]:
    """Each file pages.yml's cp lines publish that PAGES_PATHS misses, and each PAGES_PATHS entry nothing publishes."""
    from fnmatch import fnmatch
    from validate_site_links import deploy_copies
    workflow = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    sources = {source.removesuffix("/.") for source in deploy_copies(workflow).values()}
    sources.add(".github/workflows/pages.yml")
    # `cp -r site/. _site/` carries a flag, so deploy_copies skips it; read it here.
    if "cp -r site/. _site/" in workflow:
        sources.add("site")

    def covers(entry: str, source: str) -> bool:
        return fnmatch(source, entry) or source == entry or source.startswith(entry + "/")

    return [f"pages.yml publishes {x}, which PAGES_PATHS misses" for x in sorted(sources)
            if not any(covers(e, x) for e in PAGES_PATHS)] + \
           [f"PAGES_PATHS names {e}, which pages.yml does not publish" for e in PAGES_PATHS
            if not any(covers(e, x) for x in sources)]


def manual_only() -> list[str]:
    """pages.yml starts only by hand, so a merge to main never publishes the site (MRB-372)."""
    lines = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8").splitlines()
    start = lines.index("on:") + 1
    triggers = []
    for line in lines[start:]:
        if line and not line.startswith(" "):
            break
        if line.startswith("  ") and not line.startswith("   ") and line.strip():
            triggers.append(line.strip().rstrip(":"))
    return [] if triggers == ["workflow_dispatch"] else [f"pages.yml triggers: {triggers}"]


def expect(name: str, got: list[str], *needles: str) -> bool:
    ok = len(got) == len(needles) and all(any(n in g for g in got) for n in needles)
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {got}"))
    return ok


CASES = [
    ("all public surfaces carry the release", gaps()),
    ("a missing tag is a gap", gaps(tags="aaa\trefs/tags/v1.0.0",
                                    releases=[{"tagName": "v1.0.0", "isDraft": False, "isLatest": True}]),
     "v1.1.0 is not tagged"),
    ("a tag off main is a gap", gaps(on_main={"aaa"}), "not on main"),
    ("a tag at an older version is a gap", gaps(package={"bbb": '{"version": "1.0.0"}'}),
     "v1.1.0 names bbb, where package.json says 1.0.0, not 1.1.0"),
    ("a tag whose package.json git cannot show is a gap", gaps(package={}),
     "package.json at v1.1.0 (bbb) could not be read (git show bbb:package.json failed: bad object)"),
    ("a tag whose package.json is not JSON is a gap", gaps(package={"bbb": "<html>"}), "could not be read"),
    ("a tag whose package.json has no version is a gap", gaps(package={"bbb": "{}"}), "could not be read"),
    ("a tag whose package.json is not an object is a gap", gaps(package={"bbb": "[]"}), "could not be read"),
    ("a tag without a release is a gap", gaps(releases=[{"tagName": "v1.1.0", "isDraft": False, "isLatest": True}]),
     "v1.0.0 has no GitHub Release"),
    ("a draft release is a gap", gaps(releases=[{"tagName": "v1.0.0", "isDraft": True, "isLatest": False},
                                                {"tagName": "v1.1.0", "isDraft": False, "isLatest": True}]),
     "draft"),
    ("another Latest is a gap", gaps(releases=[{"tagName": "v1.0.0", "isDraft": False, "isLatest": True},
                                               {"tagName": "v1.1.0", "isDraft": False, "isLatest": False}]),
     "marks v1.0.0 as Latest"),
    ("an undeployed site change is a gap", gaps(pages=[{"headSha": "old", "conclusion": "success"}]),
     "not deployed"),
    ("a failed Pages run is a gap", gaps(pages=[{"headSha": "sss", "conclusion": "failure"}]), "not deployed"),
    ("no Pages run is a gap", gaps(pages=[]), "newest Pages run: none"),
    ("a later successful Pages run deploys the site", gaps(pages=[{"headSha": "later", "conclusion": "success"}])),
    ("nothing to deploy is no gap", gaps(site="", pages=[])),
    ("an undeployed favicon change is a gap", gaps(favicon="fff"), "last change fff is not deployed"),
    ("the check reads every path pages.yml deploys on", path_drift()),
    ("a merge to main does not publish the site", manual_only()),
    ("an annotated tag is read by its commit", gaps(tags="aaa\trefs/tags/v1.0.0\nttt\trefs/tags/v1.1.0\nbbb\trefs/tags/v1.1.0^{}")),
    ("an old social preview is a gap", gaps(served=b"old image"),
     "The social preview GitHub serves (fbb22b3adc86) is not assets/social-preview.png: upload assets/social-preview.png in Settings, General, Social preview."),
    ("a generated social preview is a gap", gaps(custom=False),
     "GitHub generates the social preview instead of serving ours: upload assets/social-preview.png in Settings, General, Social preview."),
    ("a failed download is a gap", gaps(served=None), "Could not download the social preview GitHub serves (timed out): run the check again."),
    ("a receipt at the README's Pi pin is no gap", pi_receipt_gaps(README_PI, [RECEIPT_OLD, RECEIPT_NEW])),
    ("a receipt at an older Pi pin is a gap", pi_receipt_gaps(README_PI, [RECEIPT_NEW, RECEIPT_OLD]),
     "The newest Pi install receipt tested v1.0.0, but the README sends Pi users to v1.1.0: " + PI_FIX),
    ("no Pi install receipt is a gap", pi_receipt_gaps(README_PI, []),
     "No Pi install receipt names a pin, but the README sends Pi users to v1.1.0: " + PI_FIX),
    ("a receipt naming no pin is a gap", pi_receipt_gaps(README_PI, ["# Receipt\nno command here"]),
     "No Pi install receipt names a pin, but the README sends Pi users to v1.1.0: " + PI_FIX),
    ("a README with no Pi command needs no receipt", pi_receipt_gaps("Install in Claude Code only.", [])),
    ("every passing receipt wording is no gap", wrong(PASSING)),
    ("every failing receipt wording is a gap that says so", wrong(FAILING, "records a failure or an unfinished step")),
    ("every receipt with no clear result is a gap that says so", wrong(UNKNOWN, "states no passing result")),
    ("a failing receipt's gap quotes the line and gives the fix", judged("Install: PASS\nLoad skills: FAIL"),
     'The newest Pi install receipt at v1.1.0 records a failure or an unfinished step ("Load skills: FAIL"): ' + PI_FIX),
    ("an older passing receipt does not cover a newer failing one",
     pi_receipt_gaps(README_PI, [RECEIPT_NEW, RECEIPT_NEW + " FAIL"]), "records a failure"),
    ("a passing receipt at a prerelease pin is a gap",
     pi_receipt_gaps(README_PI, [RECEIPT_NEW.replace("v1.1.0", "v1.1.0-rc.1")]), "tested v1.1.0-rc.1, but"),
    ("a passing receipt that names two pins is a gap",
     pi_receipt_gaps(README_PI, [RECEIPT_NEW + "\n" + RECEIPT_OLD]), "tested v1.0.0, v1.1.0, but"),
    ("a pin that ends its sentence is read without the full stop",
     pi_receipt_gaps(README_PI, ["Ran pi install git:github.com/MrBinnacle/skills@v1.1.0. Exit code 0."])),
    ("another repository's Pi command needs no receipt",
     pi_receipt_gaps("pi install git:github.com/someone/else@v9.9.9", [])),
    ("the check reads the newest dated receipt from the repository",
     gaps(root=make_root(README_PI, {"2026-01-02-pi-install.md": RECEIPT_OLD,
                                     "2026-01-01-pi-install.md": RECEIPT_NEW})),
     "The newest Pi install receipt tested v1.0.0, but the README sends Pi users to v1.1.0: " + PI_FIX),
    ("a Pi gap is reported beside the other gaps",
     gaps(root=make_root(README_PI, {"2026-01-01-pi-install.md": RECEIPT_OLD}), on_main={"aaa"},
          served=b"old image"),
     "names bbb, which is not on main",
     "The social preview GitHub serves (fbb22b3adc86) is not assets/social-preview.png",
     "The newest Pi install receipt tested v1.0.0, but the README sends Pi users to v1.1.0: " + PI_FIX),
    ("the newest receipt wins whatever order the disk lists files in",
     listed_backwards(make_root(README_PI, {"2026-01-01-pi-install.md": RECEIPT_OLD,
                                           "2026-01-02-pi-install.md": RECEIPT_NEW}))),
    ("a newest receipt at the pin, beside other files, is no gap",
     gaps(root=make_root(README_PI, {"2026-01-01-pi-install.md": RECEIPT_OLD,
                                     "2026-01-02-pi-install.md": RECEIPT_NEW,
                                     "2026-01-03-notes.md": RECEIPT_OLD}))),
    ("check() reads this repository when given no root", by_default()),
    ("a receipt and README in UTF-8 are read as UTF-8",
     gaps(root=make_root(README_PI + "\u00c1\n", {"2026-01-01-pi-install.md": RECEIPT_NEW + " \u00c1"}))),
]


def main() -> int:
    failed = sum(not expect(name, got, *needles) for name, got, *needles in CASES)
    print(f"{len(CASES) - failed} of {len(CASES)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
