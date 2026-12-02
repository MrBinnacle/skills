"""Merge clearance: a trusted issuer for one pull request at one exact revision (MRB-309).

The candidate must not decide the terms of its own acceptance. So:
- the policy (required context, obligations, protected paths) comes from this issuer's
  checkout, never from the candidate;
- each obligation's code is loaded from the *base* commit, which main already accepted,
  and run in an isolated interpreter over the candidate's bytes (`git archive`); no
  candidate code is imported or executed;
- a candidate that touches an obligation's code or a protected path is refused, since
  merging it would change the next baseline's verification;
- success is posted only when every obligation ran and passed, the head contains the
  current base tip, and neither moved while checking. Absent or skipped is never success.

Enforcement is the branch ruleset: it requires `policy.context` on an up-to-date head.
`merge` merges only the exact head that was cleared and reads back parents and tree.

Usage:
  python scripts/clearance.py issue --repo OWNER/NAME --pr N [--policy FILE] [--dry-run]
  python scripts/clearance.py merge --repo OWNER/NAME --pr N --receipt FILE
"""

import argparse
import fnmatch
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_POLICY = HERE / "clearance-policy.json"

# Runs in `python -I` with the base tree first on sys.path; prints the error list as JSON.
RUNNER = """
import importlib.util, json, sys
base, cand, module, func = sys.argv[1:5]
sys.path.insert(0, base + "/" + module.rsplit("/", 1)[0])
spec = importlib.util.spec_from_file_location("obligation", base + "/" + module)
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
errors = getattr(mod, func)(__import__("pathlib").Path(cand))
print(json.dumps([str(e) for e in errors]))
"""


def run(*cmd, cwd=None, input=None):
    r = subprocess.run(cmd, cwd=cwd, input=input, capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise RuntimeError(f"{' '.join(cmd[:3])} exited {r.returncode}: {r.stderr.strip()[:400]}")
    return r.stdout


def gh_json(*args):
    return json.loads(run("gh", "api", *args))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def protected_hits(changed, policy):
    pats = list(policy["protected"]) + [o["module"] for o in policy["obligations"]]
    return sorted(p for p in changed
                  if any(p.startswith(x) if x.endswith("/") else fnmatch.fnmatchcase(p, x) for x in pats))


def run_obligation(base_dir: Path, cand_dir: Path, ob) -> list[str]:
    """Error list for one obligation; a missing module or a crash is an error, never a pass."""
    if not (base_dir / ob["module"]).is_file():
        return [f"{ob['name']}: obligation code {ob['module']} is absent from the base commit"]
    r = subprocess.run([sys.executable, "-I", "-c", RUNNER, str(base_dir), str(cand_dir),
                        ob["module"], ob["function"]], capture_output=True, text=True, encoding="utf-8")
    try:
        if r.returncode:
            raise ValueError(r.stderr.strip().splitlines()[-1:] or ["no stderr"])
        errors = json.loads(r.stdout.strip().splitlines()[-1])
        assert isinstance(errors, list)
    except Exception as exc:  # crash or unreadable output: the obligation did not reach a verdict
        return [f"{ob['name']}: did not complete ({exc})"]
    return [f"{ob['name']}: {e}" for e in errors]


def decide(base_dir: Path, cand_dir: Path, changed, policy) -> list[str]:
    """All reasons to refuse; empty means every obligation ran and passed."""
    reasons = [f"changes its own verification: {p}" for p in protected_hits(changed, policy)]
    if not policy["obligations"]:
        reasons.append("policy names no obligations")
    for ob in policy["obligations"]:
        reasons += run_obligation(base_dir, cand_dir, ob)
    return reasons


class Repo:
    """A scratch bare clone holding exactly the commits named by SHA."""

    def __init__(self, slug, tmp: Path):
        self.slug, self.git = slug, tmp / "git"
        run("git", "init", "-q", "--bare", str(self.git))

    def fetch(self, *shas):
        run("git", "-C", str(self.git), "fetch", "-q", "--no-tags",
            f"https://github.com/{self.slug}.git", *shas)

    def __call__(self, *args):
        return run("git", "-C", str(self.git), *args).strip()

    def export(self, sha, dest: Path):
        dest.mkdir()
        data = subprocess.run(["git", "-C", str(self.git), "archive", "--format=tar", sha],
                              capture_output=True, check=True).stdout
        subprocess.run(["tar", "-x", "-C", str(dest)], input=data, check=True)
        return dest


def snapshot(slug, pr):
    p = gh_json(f"repos/{slug}/pulls/{pr}")
    base_tip = gh_json(f"repos/{slug}/branches/{p['base']['ref']}")["commit"]["sha"]
    return {"state": p["state"], "head": p["head"]["sha"], "head_repo": p["head"]["repo"]["full_name"],
            "base_ref": p["base"]["ref"], "base_tip": base_tip}


def issue(args):
    policy_bytes = Path(args.policy).read_bytes()
    policy = json.loads(policy_bytes)
    before = snapshot(args.repo, args.pr)
    reasons = []
    if before["state"] != "open":
        reasons.append(f"pull request is {before['state']}")
    if before["head_repo"] != args.repo:
        reasons.append(f"head is in {before['head_repo']}, not {args.repo}")
    if before["base_ref"] != policy["base"]:
        reasons.append(f"base is {before['base_ref']}, policy covers {policy['base']}")
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        repo = Repo(args.repo, tmp)
        repo.fetch(before["head"], before["base_tip"])
        if repo("merge-base", before["base_tip"], before["head"]) != before["base_tip"]:
            reasons.append(f"head does not contain the current base tip {before['base_tip'][:12]}; update the branch")
        changed = repo("diff", "--name-only", "--no-renames", before["base_tip"], before["head"]).splitlines()
        tree = repo("rev-parse", before["head"] + "^{tree}")
        base_dir = repo.export(before["base_tip"], tmp / "base")
        cand_dir = repo.export(before["head"], tmp / "cand")
        reasons += decide(base_dir, cand_dir, changed, policy)
    after = snapshot(args.repo, args.pr)
    if (after["head"], after["base_tip"]) != (before["head"], before["base_tip"]):
        print("MOVED while checking; nothing posted. Run again.", file=sys.stderr)
        return 3
    issuer_rev = run("git", "-C", str(HERE), "rev-parse", "HEAD").strip()
    receipt = {"repo": args.repo, "pr": args.pr, "head": before["head"], "base": before["base_tip"],
               "tree": tree, "policy_sha256": sha256(policy_bytes), "issuer_rev": issuer_rev,
               "issuer_sha256": sha256(Path(__file__).read_bytes()),
               "obligations": [o["name"] for o in policy["obligations"]],
               "result": "fail" if reasons else "pass", "reasons": reasons}
    digest = sha256(json.dumps(receipt, sort_keys=True).encode())[:12]
    print(json.dumps(receipt, indent=2))
    if args.receipt:
        Path(args.receipt).write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    if not args.dry_run:
        state = "failure" if reasons else "success"
        desc = (f"{receipt['result']} receipt {digest}: " + ("; ".join(reasons) or "all obligations passed"))[:140]
        run("gh", "api", f"repos/{args.repo}/statuses/{before['head']}", "-f", f"state={state}",
            "-f", f"context={policy['context']}", "-f", f"description={desc}")
        body = f"Clearance receipt `{digest}`\n\n```json\n{json.dumps(receipt, indent=2)}\n```"
        run("gh", "api", f"repos/{args.repo}/issues/{args.pr}/comments", "-F", "body=@-", input=body)
    return 1 if reasons else 0


def merge(args):
    receipt = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
    if receipt["result"] != "pass" or receipt["repo"] != args.repo or receipt["pr"] != args.pr:
        print("receipt is not a pass for this pull request", file=sys.stderr)
        return 1
    # GitHub refuses with 409 when the head moved; the ruleset refuses a missing or stale check.
    r = subprocess.run(["gh", "api", "-X", "PUT", f"repos/{args.repo}/pulls/{args.pr}/merge",
                        "-f", "merge_method=merge", "-f", f"sha={receipt['head']}"],
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        print(f"REFUSED by GitHub: {(r.stdout + r.stderr).strip()[:400]}")
        return 1
    merged = gh_json(f"repos/{args.repo}/commits/{json.loads(r.stdout)['sha']}")
    parents = [p["sha"] for p in merged["parents"]]
    ok = parents == [receipt["base"], receipt["head"]] and merged["commit"]["tree"]["sha"] == receipt["tree"]
    print(json.dumps({"merged": merged["sha"], "parents": parents, "tree": merged["commit"]["tree"]["sha"],
                      "matches_receipt": ok}, indent=2))
    return 0 if ok else 2


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("issue", "merge"):
        s = sub.add_parser(name)
        s.add_argument("--repo", required=True)
        s.add_argument("--pr", required=True, type=int)
        s.add_argument("--receipt", required=name == "merge")
    sub.choices["issue"].add_argument("--policy", default=str(DEFAULT_POLICY))
    sub.choices["issue"].add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    return issue(args) if args.cmd == "issue" else merge(args)


if __name__ == "__main__":
    sys.exit(main())
