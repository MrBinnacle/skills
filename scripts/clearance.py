"""Merge clearance: a trusted issuer for one pull request at one exact revision (MRB-309).

The candidate must not decide the terms of its own acceptance. So:
- the policy and the obligation code come from this issuer's own pinned checkout, never from
  the candidate or the base branch. The obligation runs in `python -I` over the candidate's
  exact Git blobs, read with `git cat-file`; no candidate or base-branch code is executed;
- a tree with an entry that cannot be written faithfully is refused: a symlink, a submodule,
  a path that escapes, or a name Windows cannot hold or folds onto another;
- a candidate that changes the obligation code or a protected path is refused, since merging
  it would change what the next baseline verifies;
- the required context names the issuer identity, a hash of the policy, this file and the
  obligation code. Changing any of them rotates the context, and a ruleset that requires the
  new context no longer accepts a status issued under the old one;
- success is posted only when every obligation ran and passed, the head contains the current
  base tip, GitHub's test merge has parents [base, head] and the verified tree, and nothing
  moved while checking. Absent, skipped or crashed is never success.

`--issuer app` posts with a short-lived installation token for a GitHub App that holds only
commit-status write and pull-request read on the one repository; the App's key is read only
by the principal that runs the issuer. `--issuer gh` posts with the ordinary `gh` login and
exists to show that the ruleset refuses that source. `merge` uses the ordinary login, merges
only the cleared head and reads back parents and tree.

Usage:
  python scripts/clearance.py identity [--policy FILE]
  python scripts/clearance.py issue --repo OWNER/NAME (--pr N | --all) [--issuer app|gh]
         [--app-config FILE] [--receipts DIR] [--dry-run]
  python scripts/clearance.py merge --repo OWNER/NAME --pr N --receipt FILE
"""

import argparse
import base64
import fnmatch
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_POLICY = HERE / "clearance-policy.json"
TOOLS = {"git": "git", "openssl": "openssl"}  # absolute paths when run as the issuer principal
API = "https://api.github.com"
APP_PERMISSIONS = {"statuses": "write", "pull_requests": "read", "metadata": "read"}

# Runs in `python -I` with the trusted module's directory first on sys.path; prints errors as JSON.
RUNNER = """
import importlib.util, json, sys
trusted, cand, module, func = sys.argv[1:5]
sys.path.insert(0, trusted + "/" + module.rsplit("/", 1)[0])
spec = importlib.util.spec_from_file_location("obligation", trusted + "/" + module)
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
errors = getattr(mod, func)(__import__("pathlib").Path(cand))
print(json.dumps([str(e) for e in errors]))
"""

RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))}


def run(*cmd, input=None):
    r = subprocess.run(cmd, input=input, capture_output=True)
    if r.returncode:
        raise RuntimeError(f"{' '.join(map(str, cmd[:3]))} exited {r.returncode}: "
                           f"{r.stderr.decode('utf-8', 'replace').strip()[:400]}")
    return r.stdout


def git(git_dir, *args) -> str:
    return run(TOOLS["git"], "-C", str(git_dir), *args).decode().strip()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ------------------------------------------------------------------ identity and decision

def trusted_files(policy) -> list[str]:
    return sorted({o["module"] for o in policy["obligations"]} | set(policy.get("trusted", [])))


def identity(policy_path: Path, root: Path = ROOT):
    """Issuer identity: the hash of the policy bytes, this file and every trusted code file."""
    policy = json.loads(policy_path.read_bytes())
    files = {"policy": sha256(policy_path.read_bytes()), "scripts/clearance.py": sha256(Path(__file__).read_bytes())}
    for rel in trusted_files(policy):
        p = root / rel
        files[rel] = sha256(p.read_bytes()) if p.is_file() else "absent"
    ident = sha256(json.dumps(files, sort_keys=True).encode())[:12]
    return policy, ident, f"{policy['context']}/{ident}", files


def protected_hits(changed, policy):
    pats = list(policy["protected"]) + trusted_files(policy)
    return sorted(p for p in changed
                  if any(p.startswith(x) if x.endswith("/") else fnmatch.fnmatchcase(p, x) for x in pats))


def run_obligation(trusted: Path, cand_dir: Path, ob) -> list[str]:
    """Error list for one obligation; a missing module or a crash is an error, never a pass."""
    if not (trusted / ob["module"]).is_file():
        return [f"{ob['name']}: obligation code {ob['module']} is absent from the issuer checkout"]
    r = subprocess.run([sys.executable, "-I", "-c", RUNNER, str(trusted), str(cand_dir),
                        ob["module"], ob["function"]], capture_output=True, text=True, encoding="utf-8")
    try:
        if r.returncode:
            raise ValueError(r.stderr.strip().splitlines()[-1:] or ["no stderr"])
        errors = json.loads(r.stdout.strip().splitlines()[-1])
        assert isinstance(errors, list)
    except Exception as exc:  # crash or unreadable output: the obligation did not reach a verdict
        return [f"{ob['name']}: did not complete ({exc})"]
    return [f"{ob['name']}: {e}" for e in errors]


def decide(trusted: Path, cand_dir: Path, changed, policy) -> list[str]:
    """All reasons to refuse; empty means every obligation ran and passed."""
    reasons = [f"changes its own verification: {p}" for p in protected_hits(changed, policy)]
    if not policy["obligations"]:
        reasons.append("policy names no obligations")
    for ob in policy["obligations"]:
        reasons += run_obligation(trusted, cand_dir, ob)
    return reasons


# ------------------------------------------------------------------ exact candidate bytes

def unsafe_path(p: str):
    for c in p.split("/"):
        if c in ("", ".", ".."):
            return "an empty, '.' or '..' component"
        if c.casefold() == ".git" or c.casefold().startswith("git~"):
            return "a .git component"
        if any(ch in '\\:*?"<>|' or ord(ch) < 32 or 0xDC80 <= ord(ch) <= 0xDCFF for ch in c):
            return "a character a Windows path cannot hold, or bytes that are not UTF-8"
        if c[-1] in ". ":
            return "a trailing dot or space"
        if c.split(".")[0].rstrip().casefold() in RESERVED:
            return "a reserved Windows device name"
    return None


def materialize(git_dir: Path, sha: str, dest: Path) -> list[str]:
    """Write the commit's exact blobs under dest. Refuse, writing nothing, on any entry that
    would not land as the same bytes at the same path. Returns the refusal reasons."""
    listing = run(TOOLS["git"], "-C", str(git_dir), "ls-tree", "-r", "-z", "--full-tree", sha)
    entries, reasons, seen = [], [], {}
    for rec in filter(None, listing.split(b"\0")):
        meta, raw = rec.split(b"\t", 1)
        mode, _type, oid = meta.decode().split()
        path = raw.decode("utf-8", "surrogateescape")
        why = unsafe_path(path)
        if not why and mode not in ("100644", "100755"):
            why = f"entry mode {mode} (only regular files are verified)"
        parts = path.split("/")
        for i in range(len(parts)):
            prefix = "/".join(parts[: i + 1])
            if not why and seen.setdefault(prefix.casefold(), prefix) != prefix:
                why = f"folds onto {seen[prefix.casefold()]!r} when case is ignored"
        if why:
            reasons.append(f"unsupported tree entry {path!r}: {why}")
        entries.append((oid, path))
    if reasons:
        return reasons
    out = run(TOOLS["git"], "-C", str(git_dir), "cat-file", "--batch",
              input="".join(f"{oid}\n" for oid, _ in entries).encode())
    dest.mkdir()
    root, pos = dest.resolve(), 0
    for oid, path in entries:
        nl = out.index(b"\n", pos)
        got, kind, size = out[pos:nl].decode().split()
        assert got == oid and kind == "blob", (got, kind)
        data = out[nl + 1: nl + 1 + int(size)]
        pos = nl + 1 + int(size) + 1
        target = (dest / path).resolve()
        assert target.is_relative_to(root), path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return []


# ------------------------------------------------------------------ GitHub

class ApiError(RuntimeError):
    def __init__(self, status, body):
        super().__init__(f"HTTP {status}: {body[:300]}")
        self.status = status


class Api:
    def __init__(self, token: str, principal: str):
        self.token, self.principal = token, principal

    def __call__(self, method, path, body=None):
        req = urllib.request.Request(API + path, method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {self.token}",
                                              "Accept": "application/vnd.github+json",
                                              "X-GitHub-Api-Version": "2022-11-28",
                                              "User-Agent": "skills-clearance"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            raise ApiError(e.code, e.read().decode("utf-8", "replace")) from None


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def app_api(config_path: Path, repo: str, receipts: Path | None):
    """Installation token scoped to one repository and APP_PERMISSIONS, after reading back
    that the App and its installation hold no more than that."""
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    now = int(time.time())
    head = b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    body = b64url(json.dumps({"iat": now - 60, "exp": now + 540, "iss": str(cfg["app_id"])}).encode())
    sig = run(TOOLS["openssl"], "dgst", "-sha256", "-binary", "-sign", cfg["key"],
              input=f"{head}.{body}".encode())
    jwt = Api(f"{head}.{body}.{b64url(sig)}", "app-jwt")
    app = jwt("GET", "/app")
    inst = jwt("GET", f"/repos/{repo}/installation")
    tok = jwt("POST", f"/app/installations/{inst['id']}/access_tokens",
              {"repositories": [repo.split("/")[1]], "permissions": APP_PERMISSIONS})
    api = Api(tok["token"], f"app:{app['slug']}")
    repos = sorted(r["full_name"] for r in api("GET", "/installation/repositories")["repositories"])
    readback = {"app_id": app["id"], "slug": app["slug"], "owner": app["owner"]["login"],
                "app_permissions": app["permissions"], "app_events": app["events"],
                "installation_id": inst["id"], "repository_selection": inst["repository_selection"],
                "installation_permissions": inst["permissions"], "installation_repositories": repos,
                "token_permissions": tok["permissions"], "token_expires_at": tok["expires_at"]}
    problems = [f"{k} grants more than {APP_PERMISSIONS}" for k in
                ("app_permissions", "installation_permissions", "token_permissions")
                if any(APP_PERMISSIONS.get(p) != v for p, v in readback[k].items())]
    if readback["repository_selection"] != "selected" or repos != [repo]:
        problems.append(f"installation reaches {readback['repository_selection']} {repos}, not only {repo}")
    if app["events"]:
        problems.append(f"App subscribes to events {app['events']}")
    readback["problems"] = problems
    if receipts:
        (receipts / "app-readback.json").write_text(json.dumps(readback, indent=2), encoding="utf-8")
    if problems:
        raise SystemExit("App scope readback refused: " + "; ".join(problems))
    return api


def gh_api():
    token = run("gh", "auth", "token").decode().strip()
    api = Api(token, "")
    api.principal = "gh:" + api("GET", "/user")["login"]
    return api


def snapshot(api, repo, pr):
    p = api("GET", f"/repos/{repo}/pulls/{pr}")
    base_tip = api("GET", f"/repos/{repo}/branches/{p['base']['ref']}")["commit"]["sha"]
    return {"state": p["state"], "head": p["head"]["sha"], "head_repo": (p["head"]["repo"] or {}).get("full_name"),
            "base_ref": p["base"]["ref"], "base_tip": base_tip}


def test_merge(get, repo, pr, base_tip, head, tree, tries=10, wait=3.0) -> list[str]:
    """GitHub's prospective merge must be exactly [base, head] with the verified tree."""
    for _ in range(tries):
        p = get(f"/repos/{repo}/pulls/{pr}")
        if p.get("mergeable") is not None:
            break
        time.sleep(wait)
    if p.get("mergeable") is not True or not p.get("merge_commit_sha"):
        return [f"GitHub has no clean test merge (mergeable={p.get('mergeable')})"]
    if p["head"]["sha"] != head:
        return ["head moved while reading the test merge"]
    m = get(f"/repos/{repo}/commits/{p['merge_commit_sha']}")
    reasons = []
    parents = [x["sha"] for x in m["parents"]]
    if parents != [base_tip, head]:
        reasons.append(f"test merge parents {[x[:12] for x in parents]} are not [base, head]")
    if m["commit"]["tree"]["sha"] != tree:
        reasons.append("test merge tree differs from the verified head tree")
    return reasons


def issue_one(api, repo, pr, policy_path, args):
    policy, ident, context, files = identity(policy_path)
    before = snapshot(api, repo, pr)
    reasons = []
    if before["state"] != "open":
        reasons.append(f"pull request is {before['state']}")
    if before["head_repo"] != repo:
        reasons.append(f"head is in {before['head_repo']}, not {repo}")
    if before["base_ref"] != policy["base"]:
        reasons.append(f"base is {before['base_ref']}, policy covers {policy['base']}")
    with tempfile.TemporaryDirectory() as t:
        g = Path(t) / "git"
        run(TOOLS["git"], "init", "-q", "--bare", str(g))
        run(TOOLS["git"], "-C", str(g), "fetch", "-q", "--no-tags", f"https://github.com/{repo}.git",
            before["head"], before["base_tip"])
        if git(g, "merge-base", before["base_tip"], before["head"]) != before["base_tip"]:
            reasons.append(f"head does not contain the current base tip {before['base_tip'][:12]}; update the branch")
        changed = git(g, "diff", "--name-only", "--no-renames", before["base_tip"], before["head"]).splitlines()
        tree = git(g, "rev-parse", before["head"] + "^{tree}")
        bad = materialize(g, before["head"], Path(t) / "cand")
        reasons += bad or decide(ROOT, Path(t) / "cand", changed, policy)
    if not reasons:
        reasons += test_merge(lambda p: api("GET", p), repo, pr, before["base_tip"], before["head"], tree)
    after = snapshot(api, repo, pr)
    if (after["head"], after["base_tip"]) != (before["head"], before["base_tip"]):
        print(f"PR {pr} MOVED while checking; nothing posted. Run again.", file=sys.stderr)
        return None
    receipt = {"repo": repo, "pr": pr, "head": before["head"], "base": before["base_tip"], "tree": tree,
               "context": context, "issuer_id": ident, "issuer_files": files, "issuer": api.principal,
               "obligations": [o["name"] for o in policy["obligations"]],
               "result": "fail" if reasons else "pass", "reasons": reasons,
               "issued_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    digest = sha256(json.dumps(receipt, sort_keys=True).encode())[:12]
    print(json.dumps(receipt, indent=2))
    if args.receipts:
        (Path(args.receipts) / f"pr{pr}-{before['head'][:12]}-{ident}.json").write_text(
            json.dumps(receipt, indent=2), encoding="utf-8")
    if not args.dry_run:
        desc = (f"{receipt['result']} {digest}: " + ("; ".join(reasons) or "all obligations passed"))[:140]
        api("POST", f"/repos/{repo}/statuses/{before['head']}",
            {"state": "failure" if reasons else "success", "context": context, "description": desc})
    return receipt


def issue(args):
    if args.receipts:
        Path(args.receipts).mkdir(parents=True, exist_ok=True)
    api = (app_api(Path(args.app_config), args.repo, Path(args.receipts) if args.receipts else None)
           if args.issuer == "app" else gh_api())
    prs = ([p["number"] for p in api("GET", f"/repos/{args.repo}/pulls?state=open&per_page=100")]
           if args.all else [args.pr])
    results = [issue_one(api, args.repo, n, Path(args.policy), args) for n in prs]
    if any(r is None for r in results):
        return 3
    return 1 if any(r["result"] != "pass" for r in results) else 0


def merge(args):
    receipt = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
    if receipt["result"] != "pass" or receipt["repo"] != args.repo or receipt["pr"] != args.pr:
        print("receipt is not a pass for this pull request", file=sys.stderr)
        return 1
    api = gh_api()
    # GitHub refuses with 409 when the head moved; the ruleset refuses a missing, failing or foreign check.
    try:
        r = api("PUT", f"/repos/{args.repo}/pulls/{args.pr}/merge",
                {"merge_method": "merge", "sha": receipt["head"]})
    except ApiError as e:
        print(f"REFUSED by GitHub: {e}")
        return 1
    m = api("GET", f"/repos/{args.repo}/commits/{r['sha']}")
    parents = [p["sha"] for p in m["parents"]]
    ok = parents == [receipt["base"], receipt["head"]] and m["commit"]["tree"]["sha"] == receipt["tree"]
    print(json.dumps({"merged": m["sha"], "parents": parents, "tree": m["commit"]["tree"]["sha"],
                      "matches_receipt": ok}, indent=2))
    return 0 if ok else 2


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--git", default="git")
    ap.add_argument("--openssl", default="openssl")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("identity")
    s.add_argument("--policy", default=str(DEFAULT_POLICY))
    s = sub.add_parser("issue")
    s.add_argument("--repo", required=True)
    pick = s.add_mutually_exclusive_group(required=True)
    pick.add_argument("--pr", type=int)
    pick.add_argument("--all", action="store_true")
    s.add_argument("--policy", default=str(DEFAULT_POLICY))
    s.add_argument("--issuer", choices=("app", "gh"), default="app")
    s.add_argument("--app-config")
    s.add_argument("--receipts")
    s.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("merge")
    s.add_argument("--repo", required=True)
    s.add_argument("--pr", required=True, type=int)
    s.add_argument("--receipt", required=True)
    args = ap.parse_args(argv)
    TOOLS.update(git=args.git, openssl=args.openssl)
    if args.cmd == "identity":
        _, ident, context, files = identity(Path(args.policy))
        print(json.dumps({"issuer_id": ident, "context": context, "files": files}, indent=2))
        return 0
    if args.cmd == "issue" and args.issuer == "app" and not args.app_config:
        ap.error("--issuer app needs --app-config")
    return issue(args) if args.cmd == "issue" else merge(args)


if __name__ == "__main__":
    sys.exit(main())
