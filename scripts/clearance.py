"""Merge clearance: a trusted issuer for one pull request at one exact revision (MRB-309).

The candidate must not decide the terms of its own acceptance. So:
- the policy and the obligation code come from this issuer's own pinned checkout, never from
  the candidate or the base branch. Only the files the identity hashes are staged for the
  obligation, which runs in `python -I` over the candidate's exact Git blobs; no candidate or
  base-branch code is executed;
- a tree with an entry that cannot be written faithfully is refused: a symlink, a submodule,
  an empty directory, a path that escapes, or a name Windows cannot hold, aliases, or folds
  onto another. Trees above MAX_ENTRIES or MAX_BYTES are refused before any blob is read;
- a candidate that changes the issuer, its policy, the obligation code or a protected path is
  refused, since merging it would change what verifies the next change;
- the required context names the issuer identity, a hash of the policy, this file and the
  trusted code. Changing any of them rotates the context, and a ruleset that requires the new
  context no longer accepts a status issued under the old one.

What a success status attests, and no more: every obligation ran and passed on the head's
exact tree; the head contained the base tip; GitHub's test merge was [base, head] with that
tree; and the pull request, its base and its head were unchanged from the first observation
to the last, just before posting. GitHub has no compare-and-set for a status, so the guarantee
at merge time comes from the ruleset: the status is bound to the immutable head SHA, the
branch must be up to date, and the context must come from the issuing App.

A pull request outside the policy (closed, another base, a fork head) gets a local refusal
and no status, because a status on a shared head would also reach other pull requests.

`--issuer app` posts with a short-lived installation token for a GitHub App that holds only
commit-status write and pull-request read, after reading back that the App has one
installation, on this repository alone, with no more than that. Repository objects are read
anonymously over Git, which works for a public repository only. `--issuer gh` posts with the
ordinary `gh` login and exists to show that the ruleset refuses that source. `merge` uses the
ordinary login, rechecks the pull request against the receipt, merges only the cleared head
and reads back parents and tree.

Usage:
  python scripts/clearance.py identity
  python scripts/clearance.py issue --repo OWNER/NAME (--pr N | --all) [--issuer app|gh]
         [--app-config FILE] [--receipts DIR] [--dry-run]
  python scripts/clearance.py merge --repo OWNER/NAME --pr N --receipt FILE
"""

import argparse
import base64
import fnmatch
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_POLICY = HERE / "clearance-policy.json"
TOOLS = {"git": "git", "openssl": "openssl"}  # absolute paths when run as the issuer principal
REMOTE = "https://github.com/{repo}.git"
API = "https://api.github.com"
APP_PERMISSIONS = {"statuses": "write", "pull_requests": "read", "metadata": "read"}
MAX_ENTRIES, MAX_BYTES = 20_000, 200 * 2**20
FETCH_TIMEOUT, OBLIGATION_TIMEOUT = 300, 300

# Runs in `python -I` from a staging directory that holds only the hashed trusted files.
RUNNER = """
import importlib.util, json, sys
trusted, cand, module, func = sys.argv[1:5]
sys.path.insert(0, trusted + "/" + module.rsplit("/", 1)[0])
spec = importlib.util.spec_from_file_location("obligation", trusted + "/" + module)
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
errors = getattr(mod, func)(__import__("pathlib").Path(cand))
if not isinstance(errors, list):
    raise TypeError(f"obligation returned {type(errors).__name__}, not a list")
print(json.dumps([str(e) for e in errors]))
"""

SUPERSCRIPT = "\u00b9\u00b2\u00b3"
RESERVED = {"con", "prn", "aux", "nul", "conin$", "conout$", "clock$",
            *(f"{d}{i}" for d in ("com", "lpt") for i in [*"0123456789", *SUPERSCRIPT])}


def run(*cmd, input=None, timeout=None):
    r = subprocess.run(cmd, input=input, capture_output=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"{' '.join(map(str, cmd[:3]))} exited {r.returncode}: "
                           f"{r.stderr.decode('utf-8', 'replace').strip()[:400]}")
    return r.stdout


def git(git_dir, *args, timeout=None) -> str:
    return run(TOOLS["git"], "-C", str(git_dir), *args, timeout=timeout).decode().strip()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ------------------------------------------------------------------ identity and decision

def trusted_files(policy) -> list[str]:
    files = sorted({o["module"] for o in policy["obligations"]} | set(policy.get("trusted", [])))
    for rel in files:
        if unsafe_path(rel) or not rel.startswith("scripts/"):
            raise ValueError(f"trusted path {rel!r} must be a plain path under scripts/")
    return files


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
    pats = list(policy["protected"]) + trusted_files(policy) + ["scripts/clearance.py", "scripts/clearance-policy.json"]
    return sorted(p for p in changed
                  if any(p.startswith(x) if x.endswith("/") else fnmatch.fnmatchcase(p, x) for x in pats))


def run_obligation(stage: Path, cand_dir: Path, ob) -> list[str]:
    """Error list for one obligation; a missing module or a crash is an error, never a pass."""
    if not (stage / ob["module"]).is_file():
        return [f"{ob['name']}: obligation code {ob['module']} is absent from the issuer checkout"]
    try:
        r = subprocess.run([sys.executable, "-I", "-c", RUNNER, str(stage), str(cand_dir),
                            ob["module"], ob["function"]], capture_output=True, text=True,
                           encoding="utf-8", timeout=OBLIGATION_TIMEOUT)
        if r.returncode:
            raise ValueError(r.stderr.strip().splitlines()[-1:] or ["no stderr"])
        errors = json.loads(r.stdout.strip().splitlines()[-1])
        assert isinstance(errors, list)
    except Exception as exc:  # crash, timeout or unreadable output: no verdict
        return [f"{ob['name']}: did not complete ({exc})"]
    return [f"{ob['name']}: {e}" for e in errors]


def decide(trusted: Path, cand_dir: Path, changed, policy) -> list[str]:
    """All reasons to refuse; empty means every obligation ran and passed."""
    reasons = [f"changes its own verification: {p}" for p in protected_hits(changed, policy)]
    if not policy["obligations"]:
        reasons.append("policy names no obligations")
    with tempfile.TemporaryDirectory() as s:
        stage = Path(s)
        for rel in trusted_files(policy):
            if (trusted / rel).is_file():
                (stage / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(trusted / rel, stage / rel)
        for ob in policy["obligations"]:
            reasons += run_obligation(stage, cand_dir, ob)
    return reasons


# ------------------------------------------------------------------ exact candidate bytes

def unsafe_path(p: str):
    for c in p.split("/"):
        if c in ("", ".", ".."):
            return "an empty, '.' or '..' component"
        if c.casefold() == ".git":
            return "a .git component"
        if re.search(r"~\d", c):
            return "the shape of a Windows short name, which can alias another path"
        if any(ch in '\\:*?"<>|' or ord(ch) < 32 or 0xDC80 <= ord(ch) <= 0xDCFF for ch in c):
            return "a character a Windows path cannot hold, or bytes that are not UTF-8"
        if c[-1] in ". ":
            return "a trailing dot or space"
        if c.split(".")[0].rstrip().casefold() in RESERVED:
            return "a reserved Windows device name"
    return None


def materialize(git_dir: Path, sha: str, dest: Path) -> list[str]:
    """Write the commit's exact blobs under dest. Refuse, writing nothing, on any entry that
    would not land as the same bytes at its own path. Returns the refusal reasons."""
    listing = run(TOOLS["git"], "-C", str(git_dir), "ls-tree", "-r", "-t", "-l", "-z", "--full-tree", sha)
    blobs, trees, reasons, seen, total = [], [], [], {}, 0
    for rec in filter(None, listing.split(b"\0")):
        meta, raw = rec.split(b"\t", 1)
        mode, kind, oid, size = meta.decode().split()
        path = raw.decode("utf-8", "surrogateescape")
        why = unsafe_path(path)
        if not why and mode not in ("100644", "100755", "040000"):
            why = f"entry mode {mode} (only regular files and directories are verified)"
        if not why and seen.setdefault(path.casefold(), path) != path:
            why = f"folds onto {seen[path.casefold()]!r} when case is ignored"
        if why:
            reasons.append(f"unsupported tree entry {path!r}: {why}")
        elif kind == "tree":
            trees.append(path)
        else:
            blobs.append((oid, path))
            total += int(size)
    filled = {"/".join(p.split("/")[:i]) for _, p in blobs for i in range(1, p.count("/") + 1)}
    reasons += [f"unsupported tree entry {t!r}: an empty directory" for t in trees if t not in filled]
    if len(blobs) > MAX_ENTRIES or total > MAX_BYTES:
        reasons.append(f"tree too large to verify: {len(blobs)} files, {total} bytes")
    if reasons:
        return reasons
    out = run(TOOLS["git"], "-C", str(git_dir), "cat-file", "--batch",
              input="".join(f"{oid}\n" for oid, _ in blobs).encode())
    dest.mkdir()
    root, pos = dest.resolve(), 0
    for oid, path in blobs:
        nl = out.index(b"\n", pos)
        got, kind, size = out[pos:nl].decode().split()
        assert got == oid and kind == "blob", (got, kind)
        data = out[nl + 1: nl + 1 + int(size)]
        pos = nl + 1 + int(size) + 1
        target = (dest / path).resolve()
        assert target.is_relative_to(root) and target.relative_to(root).as_posix() == path, path
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "xb") as f:  # exclusive: an alias of an earlier path fails here
            f.write(data)
    return []


def changed_paths(g, base, head) -> list[str]:
    raw = run(TOOLS["git"], "-C", str(g), "diff", "--name-only", "--no-renames", "-z", base, head)
    return [p.decode("utf-8", "surrogateescape") for p in raw.split(b"\0") if p]


def test_merge(pr, merge_ref_sha, commit_info, base_tip, head, tree) -> list[str]:
    """GitHub's prospective merge must be exactly [base, head] with the verified tree."""
    if pr.get("mergeable") is not True or not pr.get("merge_commit_sha"):
        return [f"GitHub has no clean test merge (mergeable={pr.get('mergeable')})"]
    if merge_ref_sha != pr["merge_commit_sha"]:
        return ["the test merge ref moved while checking"]
    parents, merge_tree = commit_info(merge_ref_sha)
    reasons = []
    if parents != [base_tip, head]:
        reasons.append(f"test merge parents {[x[:12] for x in parents]} are not [base, head]")
    if merge_tree != tree:
        reasons.append("test merge tree differs from the verified head tree")
    return reasons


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

    def pages(self, path):
        out, page = [], 1
        while True:
            batch = self("GET", f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
            items = batch if isinstance(batch, list) else batch["repositories"]
            out += items
            if len(items) < 100:
                return out
            page += 1


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def scope_problems(readback, repo) -> list[str]:
    problems = [f"{k} {readback[k]} grants more than {APP_PERMISSIONS}" for k in
                ("app_permissions", "installation_permissions", "token_permissions")
                if any(APP_PERMISSIONS.get(p) != v for p, v in readback[k].items())]
    if len(readback["installations"]) != 1:
        problems.append(f"the App has {len(readback['installations'])} installations, not 1")
    if readback["repository_selection"] != "selected" or readback["installation_repositories"] != [repo]:
        problems.append(f"the installation reaches {readback['repository_selection']} "
                        f"{readback['installation_repositories']}, not only {repo}")
    if readback["app_events"]:
        problems.append(f"the App subscribes to events {readback['app_events']}")
    return problems


def app_api(config_path: Path, repo: str, receipts: Path | None):
    """Installation token scoped to one repository and APP_PERMISSIONS, after reading back,
    with the App's own JWT and an unnarrowed token, that the App reaches no more than that."""
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    now = int(time.time())
    head = b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    body = b64url(json.dumps({"iat": now - 60, "exp": now + 540, "iss": str(cfg["app_id"])}).encode())
    sig = run(TOOLS["openssl"], "dgst", "-sha256", "-binary", "-sign", cfg["key"],
              input=f"{head}.{body}".encode())
    jwt = Api(f"{head}.{body}.{b64url(sig)}", "app-jwt")
    app = jwt("GET", "/app")
    installs = jwt("GET", "/app/installations")
    inst = jwt("GET", f"/repos/{repo}/installation")
    wide = Api(jwt("POST", f"/app/installations/{inst['id']}/access_tokens")["token"], "")
    repos = sorted(r["full_name"] for r in wide.pages("/installation/repositories"))
    tok = jwt("POST", f"/app/installations/{inst['id']}/access_tokens",
              {"repositories": [repo.split("/")[1]], "permissions": APP_PERMISSIONS})
    readback = {"app_id": app["id"], "slug": app["slug"], "owner": app["owner"]["login"],
                "app_permissions": app["permissions"], "app_events": app["events"],
                "installations": [{"id": i["id"], "account": i["account"]["login"],
                                   "repository_selection": i["repository_selection"]} for i in installs],
                "installation_id": inst["id"], "repository_selection": inst["repository_selection"],
                "installation_permissions": inst["permissions"], "installation_repositories": repos,
                "token_permissions": tok["permissions"], "token_expires_at": tok["expires_at"]}
    readback["problems"] = problems = scope_problems(readback, repo)
    if receipts:
        (receipts / "app-readback.json").write_text(json.dumps(readback, indent=2), encoding="utf-8")
    if problems:
        raise SystemExit("App scope readback refused: " + "; ".join(problems))
    return Api(tok["token"], f"app:{app['slug']}")


def gh_api():
    api = Api(run("gh", "auth", "token").decode().strip(), "")
    api.principal = "gh:" + api("GET", "/user")["login"]
    return api


def snapshot(api, repo, pr, tries=10, wait=3.0):
    """The pull request as GitHub reports it, waiting for mergeability, plus the base tip read
    anonymously over Git."""
    for _ in range(tries):
        p = api("GET", f"/repos/{repo}/pulls/{pr}")
        if p.get("mergeable") is not None or p["state"] != "open":
            break
        time.sleep(wait)
    ref = f"refs/heads/{p['base']['ref']}"
    line = run(TOOLS["git"], "ls-remote", REMOTE.format(repo=repo), ref, timeout=FETCH_TIMEOUT).decode().split()
    return {"state": p["state"], "head": p["head"]["sha"],
            "head_repo": (p["head"]["repo"] or {}).get("full_name"),
            "base_ref": p["base"]["ref"], "base_tip": line[0] if line[1:] == [ref] else None, "pr": p}


def eligibility(snap, repo, policy) -> list[str]:
    reasons = []
    if snap["state"] != "open":
        reasons.append(f"pull request is {snap['state']}")
    if snap["head_repo"] != repo:
        reasons.append(f"head is in {snap['head_repo']}, not {repo}")
    if snap["base_ref"] != policy["base"]:
        reasons.append(f"base is {snap['base_ref']}, policy covers {policy['base']}")
    if not snap["base_tip"]:
        reasons.append("base tip not readable")
    return reasons


def evaluate(api, repo, pr, policy_path):
    """(receipt, post): post is False when nothing may be posted for this pull request."""
    policy, ident, context, files = identity(policy_path)
    before = snapshot(api, repo, pr)
    receipt = {"repo": repo, "pr": pr, "head": before["head"], "base_ref": before["base_ref"],
               "base": before["base_tip"], "context": context, "issuer_id": ident, "issuer_files": files,
               "issuer": api.principal, "obligations": [o["name"] for o in policy["obligations"]]}
    reasons = eligibility(before, repo, policy)
    if reasons:  # outside the policy: a status on the shared head could reach another pull request
        return {**receipt, "result": "ineligible", "reasons": reasons}, False
    with tempfile.TemporaryDirectory() as t:
        g = Path(t) / "git"
        run(TOOLS["git"], "init", "-q", "--bare", str(g))
        merge_ref = f"refs/pull/{pr}/merge"
        run(TOOLS["git"], "-C", str(g), "fetch", "-q", "--no-tags", REMOTE.format(repo=repo),
            before["head"], before["base_tip"], f"+{merge_ref}:{merge_ref}", timeout=FETCH_TIMEOUT)
        if git(g, "rev-list", "--max-count=1", f"{before['base_tip']}", f"^{before['head']}"):
            reasons.append(f"head does not contain the current base tip {before['base_tip'][:12]}; update the branch")
        tree = receipt["tree"] = git(g, "rev-parse", before["head"] + "^{tree}")
        bad = materialize(g, before["head"], Path(t) / "cand")
        reasons += bad or decide(ROOT, Path(t) / "cand", changed_paths(g, before["base_tip"], before["head"]), policy)

        def commit_info(sha):
            parents = git(g, "rev-list", "--parents", "--max-count=1", sha).split()[1:]
            return parents, git(g, "rev-parse", sha + "^{tree}")
        if not reasons:
            reasons += test_merge(before["pr"], git(g, "rev-parse", merge_ref), commit_info,
                                  before["base_tip"], before["head"], tree)
    after = snapshot(api, repo, pr)
    keys = ("state", "head", "head_repo", "base_ref", "base_tip")
    if any(after[k] != before[k] for k in keys):
        return {**receipt, "result": "moved", "reasons": ["the pull request changed while checking"]}, False
    return {**receipt, "result": "fail" if reasons else "pass", "reasons": reasons}, True


def already_posted(api, repo, head, context, state, desc) -> bool:
    for s in api("GET", f"/repos/{repo}/commits/{head}/statuses?per_page=100"):
        if s["context"] == context:  # newest first: the current status for this context
            return s["state"] == state and s["description"] == desc and s["creator"]["login"] == api.login
    return False


def issue_one(api, repo, pr, policy_path, args):
    receipt, post = evaluate(api, repo, pr, policy_path)
    receipt["evaluated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    receipt["issued"] = False
    if post and not args.dry_run:
        state = "success" if receipt["result"] == "pass" else "failure"
        desc = (f"{receipt['result']}: " + ("; ".join(receipt["reasons"]) or "all obligations passed"))[:140]
        if not already_posted(api, repo, receipt["head"], receipt["context"], state, desc):
            api("POST", f"/repos/{repo}/statuses/{receipt['head']}",
                {"state": state, "context": receipt["context"], "description": desc})
        receipt["issued"] = True
    print(json.dumps(receipt, indent=2))
    if args.receipts:
        kind = "receipt" if receipt["issued"] else "report"
        (Path(args.receipts) / f"pr{pr}-{receipt['head'][:12]}-{receipt['issuer_id']}-{kind}.json").write_text(
            json.dumps(receipt, indent=2), encoding="utf-8")
    return receipt


def issue(args):
    if args.receipts:
        Path(args.receipts).mkdir(parents=True, exist_ok=True)
    if args.issuer == "app" and Path(args.policy).resolve() != DEFAULT_POLICY.resolve():
        raise SystemExit("App issuance uses only the pinned policy beside this file")
    api = (app_api(Path(args.app_config), args.repo, Path(args.receipts) if args.receipts else None)
           if args.issuer == "app" else gh_api())
    api.login = (api.principal.split(":", 1)[1] + "[bot]") if args.issuer == "app" else api.principal[3:]
    prs = [p["number"] for p in api.pages(f"/repos/{args.repo}/pulls?state=open")] if args.all else [args.pr]
    code = 0
    for n in prs:
        try:
            r = issue_one(api, args.repo, n, Path(args.policy), args)
            code = max(code, 0 if r["result"] == "pass" else 3 if r["result"] == "moved" else 1)
        except Exception:  # one pull request's failure does not stop the others, and is never a pass
            print(f"PR {n}: evaluation failed, nothing posted\n{traceback.format_exc()}", file=sys.stderr)
            code = max(code, 2)
    return code


def merge(args):
    receipt = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
    if not (receipt["result"] == "pass" and receipt.get("issued") and receipt["repo"] == args.repo
            and receipt["pr"] == args.pr):
        print("receipt is not an issued pass for this pull request", file=sys.stderr)
        return 1
    api = gh_api()
    now = snapshot(api, args.repo, args.pr)
    drift = [k for k, v in (("state", "open"), ("head", receipt["head"]), ("head_repo", args.repo),
                            ("base_ref", receipt["base_ref"]), ("base_tip", receipt["base"])) if now[k] != v]
    if drift:
        print(f"REFUSED before merging: the pull request no longer matches the receipt ({', '.join(drift)})")
        return 1
    # GitHub refuses with 409 when the head moved; the ruleset refuses a missing, failing or foreign check.
    try:
        r = api("PUT", f"/repos/{args.repo}/pulls/{args.pr}/merge", {"merge_method": "merge", "sha": receipt["head"]})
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
