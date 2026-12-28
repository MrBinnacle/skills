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

Run the issuer as `python -I -S` (Python 3.12 or later) from an admin-owned interpreter:
-I keeps this file's directory, the user site and PYTHON* variables out, and -S skips site
initialisation, so the process that reads the App key imports only the standard library.
Each pinned revision runs from its own directory, never updated in place.
scripts/clearance-setup.ps1 sets this up on Windows under a separate account that alone reads
the App key; scripts/clearance-app.html creates the App.

Known limit of `merge`: GitHub's merge call binds the head SHA but not the base branch. A
pull request retargeted between the recheck and the merge would merge elsewhere; readback
reports it afterwards. In the lab only the operator's login can retarget.

Usage:
  python -I scripts/clearance.py identity
  python -I scripts/clearance.py issue --repo OWNER/NAME (--pr N | --all) [--issuer app|gh]
         [--app-config FILE] [--receipts DIR] [--dry-run]
  python -I scripts/clearance.py merge --repo OWNER/NAME --pr N --receipt FILE

`issue` exits 0 when every pull request was cleared, 1 when any was refused, 3 when any moved
while it was checked, and 2 on any operational failure (no App token, no pull-request list, an
exception on one pull request), which outranks the others.
"""

import argparse
import base64
import fnmatch
import hashlib
import http.client
import json
import os
import re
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
SELF = Path(__file__).read_bytes()  # the bytes this process loaded, read once
DEFAULT_POLICY = HERE / "clearance-policy.json"
TOOLS = {"git": "git"}  # an absolute path when run as the issuer principal
REMOTE = "https://github.com/{repo}.git"
API = "https://api.github.com"
APP_PERMISSIONS = {"statuses": "write", "pull_requests": "read", "metadata": "read"}
MAX_ENTRIES, MAX_BYTES = 20_000, 200 * 2**20
FETCH_TIMEOUT, OBLIGATION_TIMEOUT = 300, 300
DONE = "CLEARANCE-OBLIGATION-RESULT "  # the runner's own completion record

# Runs in `python -I -S` from a staging directory that holds only the hashed trusted files.
RUNNER = """
import importlib.util, json, sys
trusted, cand, module, func = sys.argv[1:5]
sys.path.insert(0, trusted + "/" + module.rsplit("/", 1)[0])
spec = importlib.util.spec_from_file_location("obligation", trusted + "/" + module)
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
errors = getattr(mod, func)(__import__("pathlib").Path(cand))
if not isinstance(errors, list):
    raise TypeError(f"obligation returned {type(errors).__name__}, not a list")
print(%r + json.dumps([str(e) for e in errors]))
""" % DONE

SUPERSCRIPT = "\u00b9\u00b2\u00b3"
RESERVED = {"con", "prn", "aux", "nul", "conin$", "conout$", "clock$",
            *(f"{d}{i}" for d in ("com", "lpt") for i in [*"0123456789", *SUPERSCRIPT])}


# Git reads repositories anonymously: no inherited config, credential helper, header or prompt.
GIT_ENV = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0",
           "GIT_ASKPASS": "", "SSH_ASKPASS": "", "GCM_INTERACTIVE": "never"}


def run(*cmd, input=None, timeout=None):
    env = {**os.environ, **GIT_ENV} if cmd[0] == TOOLS["git"] else None
    r = subprocess.run(cmd, input=input, capture_output=True, timeout=timeout, env=env)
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


def identity(policy_path: Path, root: Path = ROOT, code=None):
    """Issuer identity: the hash of the policy bytes, this file and every trusted code file.
    Each file is read once; `code` receives the exact bytes hashed, for staging. The setup
    runs each pin from its own never-updated directory, so these bytes are the running ones."""
    raw = policy_path.read_bytes()
    policy = json.loads(raw)
    files = {"policy": sha256(raw), "scripts/clearance.py": sha256(SELF)}
    for rel in trusted_files(policy):
        p = root / rel
        data = p.read_bytes() if p.is_file() else None
        files[rel] = sha256(data) if data is not None else "absent"
        if code is not None and data is not None:
            code[rel] = data
    ident = sha256(json.dumps(files, sort_keys=True).encode())[:12]
    return policy, ident, f"{policy['context']}/{ident}", files


def protected_hits(changed, policy):
    """Changed paths that are, or on a case-insensitive filesystem alias, a protected path."""
    pats = [x.casefold() for x in [*policy["protected"], *trusted_files(policy),
                                   "scripts/clearance.py", "scripts/clearance-policy.json"]]

    def hit(p, x):
        x = x.rstrip("/")
        return p == x or p.startswith(x + "/") or x.startswith(p + "/") or fnmatch.fnmatchcase(p, x)
    return sorted(p for p in changed if any(hit(p.casefold(), x) for x in pats))


def run_obligation(stage: Path, cand_dir: Path, ob) -> list[str]:
    """Error list for one obligation; a missing module or a crash is an error, never a pass."""
    if not (stage / ob["module"]).is_file():
        return [f"{ob['name']}: obligation code {ob['module']} is absent from the issuer checkout"]
    # The interpreter failing to start (OSError) is the host's failure, not the candidate's: it
    # propagates to the operational-error path. A timeout is the candidate's.
    try:
        r = subprocess.run([sys.executable, "-I", "-S", "-c", RUNNER, str(stage), str(cand_dir),
                            ob["module"], ob["function"]], capture_output=True, text=True,
                           encoding="utf-8", timeout=OBLIGATION_TIMEOUT)
    except subprocess.TimeoutExpired as exc:
        return [f"{ob['name']}: did not complete ({exc})"]
    try:
        if r.returncode:
            raise ValueError(r.stderr.strip().splitlines()[-1:] or ["no stderr"])
        last = (r.stdout.strip().splitlines() or [""])[-1]
        if not last.startswith(DONE):
            raise ValueError("the obligation exited without returning a result")
        errors = json.loads(last[len(DONE):])
        assert isinstance(errors, list)
    except Exception as exc:  # crash or unreadable output: no verdict
        return [f"{ob['name']}: did not complete ({exc})"]
    return [f"{ob['name']}: {e}" for e in errors]


def decide(trusted, cand_dir: Path, changed, policy) -> list[str]:
    """All reasons to refuse; empty means every obligation ran and passed. `trusted` is the
    exact bytes identity() hashed ({path: bytes}), or a directory to read them from."""
    if isinstance(trusted, Path):
        trusted = {rel: (trusted / rel).read_bytes() for rel in trusted_files(policy) if (trusted / rel).is_file()}
    reasons = [f"changes its own verification: {p}" for p in protected_hits(changed, policy)]
    if not policy["obligations"]:
        reasons.append("policy names no obligations")
    missing = [rel for rel in trusted_files(policy) if rel not in trusted]
    if missing:
        return reasons + [f"trusted code {rel} is absent from the issuer checkout" for rel in missing]
    with tempfile.TemporaryDirectory() as s:
        stage = Path(s)
        for rel in trusted_files(policy):
            (stage / rel).parent.mkdir(parents=True, exist_ok=True)
            (stage / rel).write_bytes(trusted[rel])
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
    listing = run(TOOLS["git"], "-C", str(git_dir), "ls-tree", "-r", "-t", "-l", "-z", "--full-tree", sha,
                  timeout=FETCH_TIMEOUT)
    if listing.count(b"\0") > MAX_ENTRIES:
        return [f"tree too large to verify: more than {MAX_ENTRIES} entries"]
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
    if total > MAX_BYTES:
        reasons.append(f"tree too large to verify: {total} bytes")
    if reasons:
        return reasons
    out = run(TOOLS["git"], "-C", str(git_dir), "cat-file", "--batch",
              input="".join(f"{oid}\n" for oid, _ in blobs).encode(), timeout=FETCH_TIMEOUT)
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
                                     headers={**({"Authorization": f"Bearer {self.token}"} if self.token else {}),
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


ANON = Api("", "anonymous")  # public repository reads; rate-limited to 60 an hour per address


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _der_items(b: bytes) -> list[tuple[int, bytes]]:
    """The (tag, value) items of the DER SEQUENCE that is the whole of b."""
    def tlv(b, i):
        tag, n, i = b[i], b[i + 1], i + 2
        if n & 0x80:
            k = n & 0x7F
            n, i = int.from_bytes(b[i:i + k], "big"), i + k
        if i + n > len(b):
            raise ValueError("truncated DER")
        return tag, b[i:i + n], i + n
    tag, body, end = tlv(b, 0)
    if tag != 0x30 or end != len(b):
        raise ValueError("not one DER SEQUENCE")
    out, i = [], 0
    while i < len(body):
        t, v, i = tlv(body, i)
        out.append((t, v))
    return out


def rsa_key(pem: str) -> tuple[int, int, int]:
    """(n, e, d) from a PKCS#1 or unencrypted PKCS#8 RSA private key in PEM."""
    der = base64.b64decode("".join(x for x in pem.strip().splitlines() if not x.startswith("-----")))
    items = _der_items(der)
    if "BEGIN PRIVATE KEY" in pem:  # PKCS#8: version, algorithm, OCTET STRING holding PKCS#1
        items = _der_items(items[2][1])
    if len(items) < 9 or any(t != 2 for t, _ in items[:9]) or items[0][1] != b"\0":
        raise ValueError("not an RSA private key")
    n, e, d = (int.from_bytes(items[k][1], "big") for k in (1, 2, 3))
    return n, e, d


def rs256(msg: bytes, key: tuple[int, int, int]) -> bytes:
    """RSASSA-PKCS1-v1_5 with SHA-256 (RFC 8017 8.2), so no external signing tool runs.
    shortcut: not constant-time; the key never leaves this host and signs only JWTs, upgrade
    if the issuer ever signs attacker-chosen input on a shared machine."""
    n, e, d = key
    k = (n.bit_length() + 7) // 8
    t = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(msg).digest()
    em = int.from_bytes(b"\0\1" + b"\xff" * (k - len(t) - 3) + b"\0" + t, "big")
    sig = pow(em, d, n)
    if pow(sig, e, n) != em:  # a corrupt key must not produce a token request
        raise ValueError("RSA key does not verify its own signature")
    return sig.to_bytes(k, "big")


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
    sig = rs256(f"{head}.{body}".encode(), rsa_key(Path(cfg["key"]).read_text(encoding="ascii")))
    jwt = Api(f"{head}.{body}.{b64url(sig)}", "app-jwt")
    app = jwt("GET", "/app")
    installs = jwt("GET", "/app/installations")
    inst = jwt("GET", f"/repos/{repo}/installation")
    early = scope_problems({"app_permissions": app["permissions"], "installation_permissions": inst["permissions"],
                            "token_permissions": {}, "app_events": app["events"], "installations": installs,
                            "repository_selection": inst["repository_selection"],
                            "installation_repositories": [repo]}, repo)
    if early:  # refuse before minting any token
        raise SystemExit("App scope readback refused: " + "; ".join(early))
    # Inventory with a metadata-only token across the whole installation, then revoke it.
    inventory = Api(jwt("POST", f"/app/installations/{inst['id']}/access_tokens",
                        {"permissions": {"metadata": "read"}})["token"], "")
    try:
        repos = sorted(r["full_name"] for r in inventory.pages("/installation/repositories"))
    finally:
        inventory("DELETE", "/installation/token")
    if repos != [repo]:  # refuse before minting the write token
        raise SystemExit(f"App scope readback refused: the installation reaches {repos}, not only {repo}")
    tok = jwt("POST", f"/app/installations/{inst['id']}/access_tokens",
              {"repositories": [repo.split("/")[1]], "permissions": APP_PERMISSIONS})
    api = Api(tok["token"], f"app:{app['slug']}")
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
        api("DELETE", "/installation/token")
        raise SystemExit("App scope readback refused: " + "; ".join(problems))
    return api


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
    rows = run(TOOLS["git"], "ls-remote", REMOTE.format(repo=repo), ref, timeout=FETCH_TIMEOUT).decode().splitlines()
    tips = [r.split("\t")[0] for r in rows if r.split("\t")[1:] == [ref]]
    return {"state": p["state"], "head": p["head"]["sha"],
            "head_repo": (p["head"]["repo"] or {}).get("full_name"),
            "base_ref": p["base"]["ref"], "base_tip": tips[0] if len(tips) == 1 else None,
            "mergeable": p.get("mergeable"), "merge_commit_sha": p.get("merge_commit_sha"), "pr": p}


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
    """(receipt, post, before): post is False when nothing may be posted for this pull request;
    before is the first observation, which issue_one compares again just before posting."""
    code = {}
    policy, ident, context, files = identity(policy_path, code=code)
    before = snapshot(api, repo, pr)
    receipt = {"repo": repo, "pr": pr, "head": before["head"], "base_ref": before["base_ref"],
               "base": before["base_tip"], "context": context, "issuer_id": ident, "issuer_files": files,
               "issuer": api.principal, "obligations": [o["name"] for o in policy["obligations"]]}
    reasons = eligibility(before, repo, policy)
    if reasons:  # outside the policy: a status on the shared head could reach another pull request
        return {**receipt, "result": "ineligible", "reasons": reasons}, False, before
    with tempfile.TemporaryDirectory() as t:
        g = Path(t) / "git"
        run(TOOLS["git"], "init", "-q", "--bare", str(g))
        merge_ref = f"refs/pull/{pr}/merge"
        # Size the head's tree before downloading it. Repository reads are anonymous: the App
        # holds no contents permission, and a public repository needs none.
        listing = ANON("GET", f"/repos/{repo}/git/trees/{before['head']}?recursive=1")
        blobs = [e for e in listing["tree"] if e["type"] == "blob"]
        size = sum(e.get("size", 0) for e in blobs)
        if listing.get("truncated") or len(listing["tree"]) > MAX_ENTRIES or size > MAX_BYTES:
            return {**receipt, "result": "fail", "reasons": [
                f"tree too large to verify: {len(listing['tree'])} entries, {size} bytes"]}, True, before
        # Depth 1: three snapshots, never the history. Ancestry comes from GitHub's compare.
        run(TOOLS["git"], "-C", str(g), "fetch", "-q", "--no-tags", "--depth=1", REMOTE.format(repo=repo),
            before["head"], before["base_tip"], f"+{merge_ref}:{merge_ref}", timeout=FETCH_TIMEOUT)
        cmp = ANON("GET", f"/repos/{repo}/compare/{before['base_tip']}...{before['head']}")
        if cmp.get("behind_by") != 0 or cmp.get("merge_base_commit", {}).get("sha") != before["base_tip"]:
            reasons.append(f"head does not contain the current base tip {before['base_tip'][:12]}; update the branch")
        tree = receipt["tree"] = git(g, "rev-parse", before["head"] + "^{tree}")
        bad = materialize(g, before["head"], Path(t) / "cand")
        reasons += bad or decide(code, Path(t) / "cand", changed_paths(g, before["base_tip"], before["head"]), policy)

        def commit_info(sha):
            header = git(g, "cat-file", "commit", sha).split("\n\n", 1)[0].splitlines()
            parents = [x[7:] for x in header if x.startswith("parent ")]
            return parents, git(g, "rev-parse", sha + "^{tree}")
        if not reasons:
            reasons += test_merge(before["pr"], git(g, "rev-parse", merge_ref), commit_info,
                                  before["base_tip"], before["head"], tree)
    return {**receipt, "result": "fail" if reasons else "pass", "reasons": reasons}, True, before


def moved(api, repo, pr, before) -> bool:
    after = snapshot(api, repo, pr)
    keys = ("state", "head", "head_repo", "base_ref", "base_tip", "mergeable", "merge_commit_sha")
    return any(after[k] != before[k] for k in keys)


def already_posted(api, repo, head, context, state, desc, max_pages=10) -> bool:
    for page in range(1, max_pages + 1):
        batch = api("GET", f"/repos/{repo}/commits/{head}/statuses?per_page=100&page={page}")
        for s in batch:
            if s["context"].casefold() == context.casefold():  # newest first; GitHub ignores case
                return s["state"] == state and s["description"] == desc and s["creator"]["login"] == api.login
        if len(batch) < 100:
            break
    return False


def issue_one(api, repo, pr, policy_path, args, state=None):
    state = {} if state is None else state
    receipt, post, before = evaluate(api, repo, pr, policy_path)
    receipt["evaluated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    receipt["issued"] = False
    verdict = "success" if receipt["result"] == "pass" else "failure"
    desc = (f"{receipt['result']}: " + ("; ".join(receipt["reasons"]) or "all obligations passed"))[:140]
    done = post and not args.dry_run and already_posted(api, repo, receipt["head"], receipt["context"], verdict, desc)
    if post and moved(api, repo, pr, before):  # the last read before posting
        receipt = {**receipt, "result": "moved", "reasons": ["the pull request changed while checking"]}
        post = False
    if post and not args.dry_run:
        if not done:
            state["posting"] = True  # from here a failure may follow a post GitHub accepted
            api("POST", f"/repos/{repo}/statuses/{receipt['head']}",
                {"state": verdict, "context": receipt["context"], "description": desc})
        receipt["issued"] = True
        state["posted"] = True
    print(json.dumps(receipt, indent=2))
    if args.receipts:
        kind = "receipt" if receipt["issued"] else "report"
        who = re.sub(r"[^A-Za-z0-9.-]", "_", api.principal)
        (Path(args.receipts) / f"pr{pr}-{receipt['head'][:12]}-{receipt['issuer_id']}-{who}-{kind}.json").write_text(
            json.dumps(receipt, indent=2), encoding="utf-8")
    return receipt


def issue(args):
    try:
        if args.receipts:
            Path(args.receipts).mkdir(parents=True, exist_ok=True)
        api = (app_api(Path(args.app_config), args.repo, Path(args.receipts) if args.receipts else None)
               if args.issuer == "app" else gh_api())
        api.login = (api.principal.split(":", 1)[1] + "[bot]") if args.issuer == "app" else api.principal[3:]
        prs = [p["number"] for p in api.pages(f"/repos/{args.repo}/pulls?state=open")] if args.all else [args.pr]
    except (Exception, SystemExit) as e:  # no issuer or no list: an operational failure, never a refusal
        print(f"issuer could not start: {e}\n{traceback.format_exc()}", file=sys.stderr)
        return 2
    outcomes = set()
    for n in prs:
        state = {}
        try:
            r = issue_one(api, args.repo, n, DEFAULT_POLICY, args, state)
            outcomes.add(0 if r["result"] == "pass" else 3 if r["result"] == "moved" else 1)
        except Exception:  # one pull request's failure does not stop the others, and is never a pass
            what = ("status posted, but the receipt was not saved" if state.get("posted")
                    else "issuance state UNKNOWN: a status may have been posted" if state.get("posting")
                    else "evaluation failed, nothing posted")
            print(f"PR {n}: {what}\n{traceback.format_exc()}", file=sys.stderr)
            outcomes.add(2)
    # 2 (an operational failure) outranks 1 (a refusal), which outranks 3 (moved) and 0.
    return next((c for c in (2, 1, 3) if c in outcomes), 0)


def merge(args):
    receipt = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
    if not (receipt["result"] == "pass" and receipt.get("issued") is True and receipt["repo"] == args.repo
            and receipt["pr"] == args.pr):
        print("receipt is not an issued pass for this pull request", file=sys.stderr)
        return 1
    policy, _, context, _ = identity(DEFAULT_POLICY)
    if receipt["base_ref"] != policy["base"] or receipt["context"] != context:
        print(f"REFUSED before merging: the receipt is not for base {policy['base']} under {context}")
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
        api("PUT", f"/repos/{args.repo}/pulls/{args.pr}/merge", {"merge_method": "merge", "sha": receipt["head"]})
    except ApiError as e:
        if e.status in (403, 404, 405, 409, 422):
            print(f"REFUSED by GitHub: {e}")
            return 1
        print(f"merge response was ambiguous ({e}); reading back", file=sys.stderr)
    except (OSError, ValueError, http.client.HTTPException) as e:  # the merge may have landed
        print(f"merge response was ambiguous ({e}); reading back", file=sys.stderr)
    pr = api("GET", f"/repos/{args.repo}/pulls/{args.pr}")
    if not pr.get("merged"):
        print("NOT MERGED: GitHub reports the pull request unmerged after the merge call")
        return 4
    sha = pr["merge_commit_sha"]
    m = api("GET", f"/repos/{args.repo}/commits/{sha}")
    parents = [p["sha"] for p in m["parents"]]
    checks = {"parents are [base, head]": parents == [receipt["base"], receipt["head"]],
              "tree is the cleared tree": m["commit"]["tree"]["sha"] == receipt["tree"],
              "merged into the receipt's base": pr["base"]["ref"] == receipt["base_ref"],
              "merged head is the cleared head": pr["head"]["sha"] == receipt["head"]}
    print(json.dumps({"merged": sha, "base_ref": pr["base"]["ref"], "parents": parents,
                      "tree": m["commit"]["tree"]["sha"], "checks": checks,
                      "matches_receipt": all(checks.values())}, indent=2))
    return 0 if all(checks.values()) else 2


def main(argv=None):
    if sys.version_info < (3, 12):  # Path.glob(case_sensitive=) in the obligation
        raise SystemExit("clearance needs Python 3.12 or later")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--git", default="git")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("identity")
    s.add_argument("--policy", default=str(DEFAULT_POLICY))
    s = sub.add_parser("issue")
    s.add_argument("--repo", required=True)
    pick = s.add_mutually_exclusive_group(required=True)
    pick.add_argument("--pr", type=int)
    pick.add_argument("--all", action="store_true")
    s.add_argument("--issuer", choices=("app", "gh"), default="app")
    s.add_argument("--app-config")
    s.add_argument("--receipts")
    s.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("merge")
    s.add_argument("--repo", required=True)
    s.add_argument("--pr", required=True, type=int)
    s.add_argument("--receipt", required=True)
    args = ap.parse_args(argv)
    TOOLS.update(git=args.git)
    if args.cmd == "identity":
        _, ident, context, files = identity(Path(args.policy))
        print(json.dumps({"issuer_id": ident, "context": context, "files": files}, indent=2))
        return 0
    if args.cmd == "issue" and args.issuer == "app" and not args.app_config:
        ap.error("--issuer app needs --app-config")
    return issue(args) if args.cmd == "issue" else merge(args)


if __name__ == "__main__":
    sys.exit(main())
