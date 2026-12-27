"""Check what readers outside the repository see of the current release.

Run: python scripts/check_release_public.py
Run it as the last release step, after the tag is pushed. It exits 1 and names the fix for
each gap, and exits 0 only when every public surface carries the release in package.json:

- the tag v<version> exists on origin and points at a commit on main whose package.json has that version;
- every v* tag has a published GitHub Release, and v<version> is the one marked Latest;
- the newest Pages deploy on main succeeded at or after the last commit that pages.yml deploys on;
- the repository social preview GitHub serves is byte for byte assets/social-preview.png;
- the newest Pi install receipt (docs/product/receipts/*-pi-install.md, kept out of git) tested the
  pin the README's `pi install` command names, since the README sends Pi users to that pin, names no
  other pin, and says that the install passed.

In that receipt, write `Result: PASS` on a line of its own when every step passed. `PASS` alone, a
`<step>: PASS` line or table row, and `exit code 0` (or `exited 0`, `rc=0`) also count. Write
`Result: FAIL` when any step failed. One failing signal blocks whatever else the receipt says: the word
fail, a nonzero exit code, "did not pass", or a step marked NOT RUN, SKIPPED, ERROR or the like. Counts
and denials such as "0 failed" and "no failures" are not failures. A receipt with no clear result blocks.

The marketplace pin has its own check, scripts/check_marketplace_pin.py. The skills.sh
listing has no API this script can read, so it prints it as a manual step on every run.
"""
import hashlib
import json
import re
import subprocess
import urllib.request
import sys
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
REPO = "MrBinnacle/skills"
Run = Callable[[list[str]], str]
Fetch = Callable[[str], bytes]
PREVIEW = ROOT / "assets" / "social-preview.png"

# The files .github/workflows/pages.yml publishes. Keep in step with its cp lines. The workflow runs
# only by hand, so a change here is undeployed until the owner starts it after the release.
PAGES_PATHS = ["site", "assets/favicon.svg", "assets/social-preview.png", "mechanisms/verify-gate/demo-*.svg",
               ".github/workflows/pages.yml"]

MANUAL = [
    "Compare https://www.skills.sh/MrBinnacle/skills with the folders under skills/<bucket>/; "
    "give each stale name a row in RETIRED.md (AGENTS.md, after the release merges).",
]


def sh(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def tags(run: Run) -> dict[str, str]:
    """Map each v* tag on origin to the commit it names, peeling annotated tags."""
    out: dict[str, str] = {}
    for line in run(["git", "ls-remote", "--tags", "origin", "v*"]).splitlines():
        sha, ref = line.split("\t")
        name = ref.removeprefix("refs/tags/")
        if name.endswith("^{}"):
            out[name[:-3]] = sha
        else:
            out.setdefault(name, sha)
    return out


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=30) as resp:
        return resp.read()


def check(version: str, run: Run, get: Fetch, root: Path = ROOT) -> list[str]:
    gaps: list[str] = []
    tag = f"v{version}"
    found = tags(run)
    if tag not in found:
        gaps.append(f"{tag} is not tagged on origin: tag the release squash commit and push the tag.")
    else:
        try:
            run(["git", "merge-base", "--is-ancestor", found[tag], "origin/main"])
        except RuntimeError:
            gaps.append(f"{tag} names {found[tag][:7]}, which is not on main: tag the squash commit on main.")
        gaps += tag_version_gaps(version, found[tag], run)
    releases = {r["tagName"]: r for r in json.loads(run(
        ["gh", "release", "list", "--repo", REPO, "--limit", "200", "--json", "tagName,isDraft,isLatest"]))}
    for name in sorted(found):
        r = releases.get(name)
        if r is None:
            gaps.append(f"{name} has no GitHub Release: gh release create {name} --notes-file <its CHANGELOG section>.")
        elif r["isDraft"]:
            gaps.append(f"{name}'s GitHub Release is a draft: publish it.")
    latest = [n for n, r in releases.items() if r.get("isLatest")]
    if tag in found and latest != [tag]:
        gaps.append(f"GitHub marks {latest[0] if latest else 'no release'} as Latest, not {tag}: gh release edit {tag} --latest.")
    return gaps + site_gaps(run) + preview_gaps(run, get) + pi_gaps(root)


def tag_version_gaps(version: str, sha: str, run: Run) -> list[str]:
    """An older commit on main passes the ancestry check, so read the version the tagged commit carries."""
    try:
        tagged = json.loads(run(["git", "show", f"{sha}:package.json"]))["version"]
    except (RuntimeError, ValueError, KeyError, TypeError) as err:
        return [f"package.json at v{version} ({sha[:7]}) could not be read ({err}): tag the release squash commit."]
    if tagged != version:
        return [f"v{version} names {sha[:7]}, where package.json says {tagged}, not {version}: "
                "tag the release squash commit."]
    return []


def preview_gaps(run: Run, get: Fetch) -> list[str]:
    """GitHub serves the uploaded social preview unchanged, so its bytes must equal the asset's."""
    repo = json.loads(run(["gh", "api", "graphql", "-f", "query={repository(owner:\"MrBinnacle\",name:\"skills\")"
                           "{openGraphImageUrl usesCustomOpenGraphImage}}"]))["data"]["repository"]
    fix = "upload assets/social-preview.png in Settings, General, Social preview."
    if not repo["usesCustomOpenGraphImage"]:
        return [f"GitHub generates the social preview instead of serving ours: {fix}"]
    try:
        served = hashlib.sha256(get(repo["openGraphImageUrl"])).hexdigest()
    except OSError as err:  # urllib's URLError and HTTPError are OSErrors
        return [f"Could not download the social preview GitHub serves ({err}): run the check again."]
    if served != hashlib.sha256(PREVIEW.read_bytes()).hexdigest():
        return [f"The social preview GitHub serves ({served[:12]}) is not assets/social-preview.png: {fix}"]
    return []


PI_PIN = re.compile(r"pi install git:github\.com/MrBinnacle/skills@([\w.+-]*\w)")

# How a receipt states a result. A verdict word counts where a verdict stands: alone in capitals at the
# start of a statement, or in any case after a label's colon, equals sign or table bar.
VERDICT = r"(?:^\W*(?:{0})|[:=|]\W*(?i:{0}))"
PASSED = re.compile(VERDICT.format("PASS(?:ED)?") + r"(?=\s*(?:$|[.,;|(])|\s+[-\u2013\u2014]\s)")
UNFINISHED = re.compile(VERDICT.format(
    r"(?:NOT (?:RUN|TESTED|CHECKED|INSTALLED|LOADED|DONE|OK)|SKIPPED|BLOCKED|ERROR|UNKNOWN|PENDING|PARTIAL|INCOMPLETE"
    r"|ABORTED|TIMEOUT|TIMED OUT|TODO|TBD|N/A)\b"))
FAILED = re.compile(r"(?i)\bfail(?:s|ed|ing|ures?)?\b|\bnon-?zero\b|[\u274c\u2717\u2718]|^\W*(?:error|fatal):"
                    r"|(?:\b(?:not|never|cannot|no)|n['\u2019]t|(?<![\w.])0)(?: \w+){0,2} pass(?:ed)?\b"
                    r"|\b(?:result|verdict|outcome|status)\s*[:=]\W*(?!pass(?:ed)?\b)\w")
# Counts and denials that name failure without reporting one. In capitals, FAIL must follow its denial directly.
NO_FAILURE = re.compile(r"(?:\b(?i:no|zero|without|never|nothing|none|not)|n['\u2019]t|(?<![\w.])0)"
                        r"(?:(?: \w+){0,2} fail\w*| FAIL\w*)|\b(?i:fail\w*)\s*[:=]?\s*(?i:0|none)(?=\s*(?:$|[.,;)]))")
EXIT = re.compile(r"(?i)\b(?:exit(?:ed|s)?|rc|return code)(?: (?:with|code|status|was|is|of))*[\s:=|]*(-?\d+)\b(?!/|\.\d)")
# Words that make a statement about something other than what this install did.
HEDGE = re.compile(r"(?i)\b(?:expect\w*|should|must|would|if|unless|until|pi (?:remove|list))\b|<!--|\[ \]"
                   r"|(?:\b(?:not|never)|n['\u2019]t)\b.*\b(?:exit|rc|return|pass)")
WRAPPED = re.compile(r"(?i)(\b(?:not|never|no|without|expected|should|must|exit|code|status)|n['\u2019]t)(:?)\s*\n\s*")


def receipt_result(receipt: str) -> tuple[bool, str]:
    """Whether the receipt states a pass, and the first statement in it that reports a failure, if any."""
    passed = False
    text = WRAPPED.sub(r"\1\2 ", re.sub(r"[*`]", "", receipt).replace("_", " "))
    for said in re.split(r"\n|;\s*|(?<=[.!?])\s+", text):
        codes = [int(code) for code in EXIT.findall(said)]
        rest = NO_FAILURE.sub("#", EXIT.sub("#", said))
        if any(codes) or FAILED.search(rest) or UNFINISHED.search(rest):
            return False, said.strip()
        passed = passed or bool(codes or PASSED.search(rest)) and not HEDGE.search(said)
    return passed, ""


def pi_receipt_gaps(readme: str, receipts: list[str]) -> list[str]:
    """The newest receipt must record a passing install of the README's Pi pin. Receipts are given oldest first."""
    pin = PI_PIN.search(readme)
    if not pin:
        return []
    fix = (f"run the Pi install receipt at {pin[1]} and save it as docs/product/receipts/<date>-pi-install.md "
           "(see the newest receipt for the steps). Name only that pin, and give the result on a line of its own: "
           "`Result: PASS`, or `Result: FAIL` if any step failed.")
    tested = sorted(set(PI_PIN.findall(receipts[-1]))) if receipts else []
    if not tested:
        return [f"No Pi install receipt names a pin, but the README sends Pi users to {pin[1]}: {fix}"]
    if tested != [pin[1]]:
        return [f"The newest Pi install receipt tested {', '.join(tested)}, but the README sends Pi users to {pin[1]}: {fix}"]
    passed, failure = receipt_result(receipts[-1])
    if failure:
        return [f'The newest Pi install receipt at {pin[1]} records a failure or an unfinished step ("{failure}"): {fix}']
    if not passed:
        return [f"The newest Pi install receipt at {pin[1]} states no passing result: {fix}"]
    return []


def pi_gaps(root: Path) -> list[str]:
    """Read the README and the dated Pi install receipts under root, oldest first."""
    receipts = sorted((root / "docs" / "product" / "receipts").glob("*-pi-install.md"))
    return pi_receipt_gaps((root / "README.md").read_text(encoding="utf-8"),
                           [f.read_text(encoding="utf-8") for f in receipts])


def site_gaps(run: Run) -> list[str]:
    """The newest Pages run on main must succeed at, or after, the last commit it deploys on."""
    site = run(["git", "log", "-1", "--format=%H", "origin/main", "--", *PAGES_PATHS])
    if not site:
        return []
    runs = json.loads(run(["gh", "run", "list", "--repo", REPO, "--workflow", "pages.yml", "--branch", "main",
                           "--limit", "1", "--json", "headSha,conclusion"]))
    if runs and runs[0]["conclusion"] == "success":
        try:
            run(["git", "merge-base", "--is-ancestor", site, runs[0]["headSha"]])
            return []
        except RuntimeError:
            pass
    seen = f"{runs[0]['headSha'][:7]} ({runs[0]['conclusion'] or 'running'})" if runs else "none"
    return [f"The site's last change {site[:7]} is not deployed (newest Pages run: {seen}): "
            "run the Pages workflow on main and wait for it to succeed."]


def main() -> int:
    version = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
    sh(["git", "fetch", "--quiet", "--tags", "origin"])  # a stale origin/main reads a new tag as off main
    gaps = check(version, sh, fetch)
    for gap in gaps:
        print("FAIL ", gap)
    for step in MANUAL:
        print("CHECK", step)
    print(f"public release check: {'PASS' if not gaps else f'{len(gaps)} gap(s)'} at v{version}")
    return 1 if gaps else 0


if __name__ == "__main__":
    sys.exit(main())
