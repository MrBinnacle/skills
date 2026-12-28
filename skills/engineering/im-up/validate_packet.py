#!/usr/bin/env python3
"""Validate one session-boundary packet with Python standard-library code."""
from __future__ import annotations

import argparse
import hashlib
import json
import ntpath
import os
import posixpath
import re
import secrets
import signal
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from pathlib import Path

START = "<!-- SESSION-PACKET-V1"
END = "SESSION-PACKET-V1 -->"
REQUIRED = [
    "packet_version", "packet_id", "created_at", "repository", "tests",
    "skills_dispatched", "objective", "next_action", "scope", "blockers",
    "wake_conditions", "failed_approaches", "claims", "references",
]
# Published token shapes. Keep the same list in mechanisms/session-packet/packet.ts.
SECRET_PATTERNS = [
    re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9]{22}"),
    re.compile(r"ghs_[0-9]+_eyJ[A-Za-z0-9_-]{10,}"),
    re.compile(r"(?<![A-Za-z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Za-z0-9])"),
    re.compile(r"(?:xox[a-z]|xapp)-[0-9]+-[A-Za-z0-9-]{20,}"),
    re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"),
    re.compile(r"(?<![A-Za-z0-9])glpat-[A-Za-z0-9_-]{20,}"),
    re.compile(r"(?<![A-Za-z0-9])npm_[A-Za-z0-9]{36}"),
    re.compile(r"(?<![A-Za-z0-9])AIza[A-Za-z0-9_-]{35}"),
    re.compile(r"(?<![A-Za-z0-9])[sr]k_live_[A-Za-z0-9]{16,}"),
]
CONFIG_KEYS = (
    "packet_dir", "state_file", "receiver_checks", "trusted_probe_commands",
    "close_commit", "wake_conditions", "receiver_check_cache",
)
# Config keys that name a file or folder. One outside the repository is used only after a yes.
PLACE_KEYS = ("packet_dir", "state_file", "receiver_check_cache")
SCAFFOLD_MARKER = "__REQUIRED__"
TREE_DIGEST = re.compile(r"v1:[0-9a-f]{64}")
# Bytes one tree digest reads. A file that does not fit is held by its size and modification time.
DIGEST_LIMIT = 256 * 1024 * 1024
# The longest packet, config or state file that is read.
TEXT_LIMIT = 16 * 1024 * 1024
# A commit's own id, whole or shortened. A name such as HEAD moves to other commits.
COMMIT_ID = re.compile(r"[0-9a-fA-F]{7,64}")
PLACEHOLDER_TOKENS = ("TODO", "TBD")
LIST_PREFIX = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+|>\s*)*")
# A receiver check signals through stdout and always exits zero, so it cannot
# fail and cannot gate anything. Name the known instance rather than guess.
UNFAILABLE_CHECK = re.compile(r"^\s*git\s+status(\s+--porcelain(=\S+)?)*\s*$")
# Receiver-check cache: a cached pass this old is not served. The check runs
# and is compared with it. A disagreement fails the open.
CACHE_WEEKLY_DAYS = 7
CACHE_KEY_VERSION = "key-v4"
# Long enough for a test suite, not for a hang on a lock or a prompt.
CHECK_TIMEOUT_S = 600
KILL_GRACE_S = 5


class PacketError(ValueError):
    pass


class ApprovalNeeded(PacketError):
    """The config names commands that the person has not approved. `payload` is what to show them."""

    def __init__(self, message: str, payload: dict):
        super().__init__(message)
        self.payload = payload


def as_data(value, limit: int = 300) -> str:
    """Text that a packet or repository supplied, as one quoted line that cannot spell a tag."""
    text = str(value)
    quoted = json.dumps(text if len(text) <= limit else text[:limit] + "...")
    return re.sub("[<>&`]", lambda m: f"\\u{ord(m[0]):04x}", quoted)


def show(receipt: dict) -> None:
    """Print a receipt as JSON. Text quoted in it cannot spell a tag."""
    print(re.sub(r"<(?=[A-Za-z/!?])", r"\\u003c", json.dumps(receipt, indent=2)))


def read_text(path) -> str:
    """The text of a regular file. A FIFO or a device would block, or never end."""
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise PacketError(f"{path} is not a regular file")
        with os.fdopen(fd, "rb", closefd=False) as handle:
            held = handle.read(TEXT_LIMIT + 1)
    finally:
        os.close(fd)
    if len(held) > TEXT_LIMIT:
        raise PacketError(f"{path} is larger than {TEXT_LIMIT // 1024 // 1024} MB")
    try:
        return held.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise PacketError(f"{path} is not UTF-8 text: {exc}") from exc


def _is_program(file: str) -> bool:
    return os.path.isfile(file) and os.access(file, os.X_OK)


def find_program(name: str, path: str | None = None, windows: bool = os.name == "nt", exists=_is_program) -> str | None:
    """The full path of a program, from the absolute folders on PATH only.

    Windows otherwise looks in the current folder first, so a `git.exe` that a cloned repository
    carries would run in place of Git. An empty or relative PATH entry does the same everywhere.
    """
    flavour = ntpath if windows else posixpath
    for folder in (os.environ.get("PATH", "") if path is None else path).split(flavour.pathsep):
        folder = folder.strip('"') if windows else folder
        if not flavour.isabs(folder) or (windows and not ntpath.splitdrive(folder)[0]):
            continue
        for file in ([f"{name}.com", f"{name}.exe"] if windows else [name]):
            if exists(flavour.join(folder, file)):
                return flavour.join(folder, file)
    return None


def run(cmd: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run a trusted command, decoding its output as UTF-8 with replacement.

    Never the caller's locale encoding: on a cp1252 host a check printing a
    character outside cp1252 crashed the validator (issue #372). A check that
    outruns CHECK_TIMEOUT_S fails with exit 124, as coreutils `timeout` does.
    Every command comes from a config that load_config let through. On Windows
    cmd.exe would look for its program in the repository before PATH; the
    variable stops that, as `sh` does anyway.
    """
    env = dict(os.environ, NoDefaultCurrentDirectoryInExePath="1") if os.name == "nt" else None
    proc = subprocess.Popen(
        cmd, cwd=cwd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        encoding="utf-8", errors="replace", start_new_session=os.name != "nt", env=env,
    )
    try:
        stdout, stderr = proc.communicate(timeout=CHECK_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        kill_tree(proc)
        return subprocess.CompletedProcess(cmd, 124, "", f"timed out after {CHECK_TIMEOUT_S}s")
    except BaseException:
        # The caller was interrupted (SIGINT, or SIGTERM via main's handler). The check
        # runs in its own session, so nothing else ends it; a hung check outlived the
        # validator with no limit on POSIX (#647).
        kill_tree(proc)
        raise
    return subprocess.CompletedProcess(cmd, proc.returncode, stdout, stderr)


def kill_tree(proc: subprocess.Popen[str]) -> None:
    """End the shell and its children: the check is a child, and it holds the pipes."""
    if os.name == "nt":
        taskkill = find_program("taskkill")
        if taskkill:
            subprocess.run([taskkill, "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        else:
            proc.kill()
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):  # macOS: PermissionError once the shell has exited.
            pass
    try:
        proc.communicate(timeout=KILL_GRACE_S)
    except subprocess.TimeoutExpired:
        pass  # A child that left the tree still holds the pipes; the limit still holds.


# Options for every git call: no hook file, file-system monitor, signature check or housekeeping that the
# repository's own settings name starts, a repository hidden in an ordinary folder is not opened, and no index is written.
QUIET_GIT = (
    "--no-optional-locks", "-c", "core.fsmonitor=false", "-c", f"core.hooksPath={os.devnull}",
    "-c", "safe.bareRepository=explicit", "-c", "maintenance.auto=false", "-c", "log.showSignature=false",
)
# The git commands used here that can pass a file through a filter program, or write an index or a branch that a hook watches.
FILTERING = {"add", "commit", "diff", "status"}
# The one protocol git may use for an object it lacks. It has a name that no remote can know, so nothing is fetched.
NO_PROTOCOL = f"none-{secrets.token_hex(8)}"


def run_git(cwd: Path | None, *args: str) -> subprocess.CompletedProcess[bytes]:
    """Run git without starting any program that the repository's own settings name."""
    program = find_program("git")
    if program is None:
        raise PacketError("git was not found in any absolute folder on PATH")
    options = list(QUIET_GIT)
    if args[0] in FILTERING:
        off = [("filter", name, ("clean=", "smudge=", "process=", "required=false")) for name in sorted(repository_filters(cwd))]
        # Git 2.54 and later also run hooks written in the settings. The person's own are off too, as core.hooksPath does for hook files.
        off += [("hook", name, ("enabled=false",)) for name in _names(settings_named(cwd, r"^hook\."))]
        for kind, name, values in off:
            if re.search(r"[=\r\n]", name):  # -c cannot carry it, so git would run the program after all
                raise PacketError(f"the repository's git settings name a {kind} {as_data(name)} that cannot be switched off")
            for value in values:
                options += ["-c", f"{kind}.{name}.{value}"]
    # Git fetches an object that a partial clone lacks, with a program the settings can name.
    env = dict(os.environ, GIT_ALLOW_PROTOCOL=NO_PROTOCOL)
    return subprocess.run([program, *options, *args], cwd=cwd, capture_output=True, env=env)


def settings_named(cwd: Path, pattern: str) -> list[tuple[bool, str]]:
    """The git settings that match, each with whether the repository itself gives it, not the person."""
    listed = run_git(cwd, "config", "--null", "--show-scope", "--name-only", "--get-regexp", pattern)
    if listed.returncode not in (0, 1, 128):  # 1: none. 128: not a repository, and the real call says so.
        raise PacketError(listed.stderr.decode("utf-8", "replace").strip() or "git config failed")
    fields = os.fsdecode(listed.stdout).split("\0")
    return [(scope in ("local", "worktree"), name) for scope, name in zip(fields[::2], fields[1::2])]


def local_settings(cwd: Path, pattern: str) -> list[str]:
    """Names of the git settings that match and that the repository itself gives, not the person."""
    return [name for own, name in settings_named(cwd, pattern) if own]


def _names(found: Iterable[tuple[bool, str]]) -> list[str]:
    """The middle part of each setting: `x` in filter.x.clean."""
    return sorted({m[1] for _, key in found if (m := re.fullmatch(r"[^.]*\.(.*)\.[^.]*", key, re.S))})


def repository_filters(cwd: Path) -> set[str]:
    """Filters named by the repository's own settings, or by those of a submodule, where git looks too.

    The person's own filters count as well once the repository names a Git LFS extension: LFS itself would start it.
    """
    found: list[tuple[bool, str]] = []
    folders = [cwd]
    while folders:
        folder = folders.pop()
        found += settings_named(folder, r"^(filter|lfs\.extension)\.")
        top = run_git(folder, "rev-parse", "--show-toplevel")
        if top.returncode == 0:
            root = Path(os.fsdecode(top.stdout).rstrip("\r\n"))
            for line in _git_lines(root, "ls-files", "-s"):
                entry, _, printed = line.partition(b"\t")
                path = root / os.fsdecode(_name_bytes(printed))
                if entry.startswith(b"160000 ") and not path.is_symlink() and (path / ".git").exists():
                    folders.append(path)
    extended = any(own and key.startswith("lfs.") for own, key in found)
    return set(_names((own, key) for own, key in found if key.startswith("filter.") and (own or extended)))


def git(cwd: Path, *args: str) -> str:
    result = run_git(cwd, *args)
    if result.returncode != 0:
        raise PacketError(result.stderr.decode("utf-8", "replace").strip() or "git command failed")
    return result.stdout.decode("utf-8", "replace").strip()


# HEAD, branch, and each tracked file that differs from HEAD with what it holds.
RepoIdentity = tuple[str, str, dict[str, str]]


def repo_identity(repo_root: Path) -> RepoIdentity:
    """The revision and tracked content a verdict binds to."""
    return (
        git(repo_root, "rev-parse", "HEAD"),
        git(repo_root, "branch", "--show-current"),
        tracked_changes(repo_root),
    )


def tracked_changes(repo_root: Path) -> dict[str, str]:
    """Tracked files whose working copy differs from HEAD, or that git was told not to look at
    (assume-unchanged, skip-worktree), each with its mode and a hash of its bytes.

    The hash is what shows a second edit to a file that was already modified
    (MRB-372).
    """
    top = Path(git(repo_root, "rev-parse", "--show-toplevel"))
    diff = run_git(repo_root, "diff", "--name-only", "--no-relative", "--no-ext-diff", "-z", "HEAD")
    if diff.returncode != 0:
        raise PacketError(diff.stderr.decode("utf-8", "replace").strip() or "git diff failed")
    listed = run_git(top, "ls-files", "-v", "-z")
    if listed.returncode != 0:
        raise PacketError(listed.stderr.decode("utf-8", "replace").strip() or "git ls-files failed")
    # Assume-unchanged shows as a lower-case letter, skip-worktree as S.
    hidden = [entry[2:] for entry in os.fsdecode(listed.stdout).split("\0") if re.match("[a-zS] ", entry)]
    changes: dict[str, str] = {}
    linked: dict[str, bool] = {}
    for name in [*filter(None, os.fsdecode(diff.stdout).split("\0")), *hidden]:
        path = top / name
        if behind_link(str(top), name, linked):
            changes[name] = "deleted"
            continue
        try:
            found = path.lstat()
            mode = found.st_mode
            if stat.S_ISDIR(mode):
                changes[name] = "submodule " + git(path, "rev-parse", "HEAD")
                continue
            if stat.S_ISLNK(mode):
                held = os.fsencode(os.readlink(path))
            elif stat.S_ISREG(mode) and found.st_size <= DIGEST_LIMIT:
                held = path.read_bytes()
            else:  # too large to read, or a FIFO or device, which could block or never end
                held = f"{found.st_size} {found.st_mtime_ns}".encode()
            changes[name] = f"{mode:o} {hashlib.sha256(held).hexdigest()}"
        except (FileNotFoundError, NotADirectoryError):
            changes[name] = "deleted"
    return changes


def is_link(path: str | os.PathLike[str], held: os.stat_result | None = None) -> bool:
    """Whether `path` is a symbolic link or, on Windows, a junction, which `os.path.islink` does not count."""
    try:
        held = held or os.lstat(path)
    except OSError:
        return False
    return stat.S_ISLNK(held.st_mode) or getattr(held, "st_reparse_tag", 0) == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", None)


def behind_link(top: str, name: str, known: dict[str, bool]) -> bool:
    """Whether a folder on the way to `name` is a link. Git holds such a file for deleted, and what
    lies behind the link is not the repository's."""
    parent = posixpath.dirname(name)
    if not parent:
        return False
    if parent not in known:
        known[parent] = behind_link(top, parent, known) or is_link(f"{top}/{parent}")
    return known[parent]


def identity_drift(entry: RepoIdentity, final: RepoIdentity) -> list[str]:
    """Refuse a verdict whose probes or checks changed the tree they passed on.

    A probe or check that commits or switches branch (MRB-350), or changes a
    tracked file (MRB-372), passes against a state the packet never named, so
    the verdict binds to no single one. The identity is read before the first
    probe, after each command probe and receiver check, and after the last
    one. This sees a change that is still there at a read, not one made and
    undone between two reads.
    """
    if entry == final:
        return []
    if entry[:2] == final[:2]:
        names = sorted(n for n in entry[2].keys() | final[2].keys() if entry[2].get(n) != final[2].get(n))
        more = f" and {len(names) - 5} more" if len(names) > 5 else ""
        return [
            f"tracked files changed during validation: {', '.join(names[:5])}{more}. "
            "A probe or check changed them, so no verdict binds to one state of the tree."
        ]
    return [
        f"repository moved during validation: HEAD {entry[0]} -> {final[0]}, "
        f"branch {entry[1]!r} -> {final[1]!r}. A probe or check changed it, so "
        "no verdict binds to one revision."
    ]


ESCAPES = {"a": "\a", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v"}


def tree_excludes(repo_root: Path, *paths) -> list[str]:
    """`paths` inside the repository, relative to its root with forward slashes."""
    excludes = []
    for path in paths:
        try:
            relative = Path(os.path.relpath(repo_root / path, repo_root)).as_posix()
        except ValueError:  # another drive
            continue
        if relative != "." and relative.split("/")[0] != "..":
            excludes.append(relative)
    return excludes


def status_porcelain(repo_root: Path, excludes: list[str] = []) -> str:
    """`git status --porcelain` without the packets: a packet must not make itself stale."""
    pathspec = ["--", ":/", *(f":(exclude,literal){path}" for path in excludes)] if excludes else []
    result = run_git(repo_root, "status", "--porcelain", *pathspec)
    if result.returncode != 0:
        raise PacketError(result.stderr.decode("utf-8", "replace").strip() or "git status failed")
    return result.stdout.decode("utf-8", "replace").rstrip()


def _git_lines(top: Path, *args: str) -> list[bytes]:
    result = run_git(top, *args)
    if result.returncode != 0:
        raise PacketError(result.stderr.decode("utf-8", "replace").strip() or f"git {args[0]} failed")
    return [line for line in result.stdout.split(b"\n") if line]


def _name_bytes(printed: bytes) -> bytes:
    """The bytes of a name as git prints it: a name with odd characters is quoted, with escapes."""
    if not printed.startswith(b'"'):
        return printed
    raw = re.sub(
        r"\\([0-7]{3}|.)",
        lambda m: chr(int(m[1], 8)) if len(m[1]) == 3 else ESCAPES.get(m[1], m[1]),
        printed[1:-1].decode("latin-1"),
    )
    return raw.encode("latin-1")


class TreeDigest:
    """One hash over what `git status` cannot tell apart: the bytes behind each path it names.

    The same tree gives the same value in mechanisms/session-packet/digest.ts; both are tested
    against fixture-tree-digest.md. Every tracked file is read, not only the ones git calls
    modified: without its filters git cannot say which those are.

    `value` is the digest, `files` every file on disk that went in with the time its content or mode
    last changed, and `unread` counts the files held by size and time only.
    """

    def __init__(self, repo_root: Path, excludes: list[str] = [], limit: int | None = None):
        self.left = DIGEST_LIMIT if limit is None else limit
        self.unread = 0
        self.files: list[tuple[str, float]] = []
        self.value = self._digest(repo_root, excludes, self.files)

    def _digest(self, repo_root: Path, excludes: list[str], files: list[tuple[str, float]]) -> str:
        top = Path(git(repo_root, "rev-parse", "--show-toplevel"))
        prefix = git(repo_root, "rev-parse", "--show-prefix")
        skipped = [os.fsencode(posixpath.normpath(posixpath.join(prefix, path))) for path in excludes]

        def kept(name: bytes) -> bool:
            return not any(name == path or name.startswith(path + b"/") for path in skipped)

        total = hashlib.sha256()
        paths: set[bytes] = set()
        submodules: set[bytes] = set()
        for line in _git_lines(top, "ls-files", "-s"):
            entry, _, printed = line.partition(b"\t")
            name = _name_bytes(printed)
            if not kept(name):
                continue
            total.update(entry + b" " + name + b"\0")
            paths.add(name)
            if entry.startswith(b"160000 "):
                submodules.add(name)
        for line in _git_lines(top, "ls-files", "-o", "--exclude-standard"):
            name = _name_bytes(line).removesuffix(b"/")
            if kept(name):
                paths.add(name)
        total.update(b"\0")
        linked: dict[str, bool] = {}
        for name in sorted(paths):
            shown = name.decode("utf-8", "replace")
            path = os.fsencode(top) + b"/" + name
            try:
                try:
                    if behind_link(str(top), os.fsdecode(name), linked):
                        raise FileNotFoundError
                    found = os.lstat(path)
                except (FileNotFoundError, NotADirectoryError):
                    held = "missing"
                else:
                    held = self._held(path, found, name in submodules)
                    files.append((shown, max(found.st_mtime, found.st_ctime)))
            except OSError as exc:
                raise PacketError(f"cannot read {shown}, so a later change to it could not be seen: {exc}") from exc
            total.update(name + b"\0" + held.encode("ascii") + b"\0")
        return "v1:" + total.hexdigest()

    def _held(self, path: bytes, found: os.stat_result, is_submodule: bool) -> str:
        mode = found.st_mode
        if stat.S_ISDIR(mode):
            if not is_submodule or not os.path.exists(path + b"/.git"):
                return "directory"
            root = Path(os.fsdecode(path))
            head = run_git(root, "rev-parse", "--verify", "--quiet", "HEAD").stdout.decode("ascii", "replace")
            return f"submodule {head.strip()} {self._digest(root, [], [])}"
        if stat.S_ISLNK(mode):
            return "link " + hashlib.sha256(os.fsencode(os.readlink(path))).hexdigest()
        if not stat.S_ISREG(mode):
            return "other"
        # Git's own rule, the owner's bit. Windows has no such bit, and its runtimes invent different ones.
        kind = "executable" if os.name != "nt" and mode & 0o100 else "file"
        if found.st_size > self.left:
            self.unread += 1
            return f"{kind} unread {found.st_size} {found.st_mtime_ns // 1_000_000}"
        self.left -= found.st_size
        with open(path, "rb") as handle:
            return f"{kind} {hashlib.sha256(handle.read()).hexdigest()}"


def measure_tree(repo_root: Path, packet_dir) -> dict[str, str]:
    """The manifest fields that record uncommitted work. A clean tree needs no digest."""
    excludes = tree_excludes(repo_root, packet_dir)
    status = status_porcelain(repo_root, excludes)
    if not status:
        return {"status_porcelain": ""}
    return {"status_porcelain": status, "tree_digest": TreeDigest(repo_root, excludes).value}


def compare_tree(data: dict, repo_root: Path, excludes: list[str]) -> tuple[list[str], list[str]]:
    """Refuse a packet whose uncommitted content is not the tree's. Returns (errors, notes)."""
    expected = data.get("repository", {})
    recorded = str(expected.get("status_porcelain") or "").strip()
    status = status_porcelain(repo_root, excludes)
    # Up to v4.4.1 the packet directory was not left out of the recorded text.
    if recorded not in (status.strip(), status_porcelain(repo_root).strip()):
        return [f"status drift: packet={as_data(recorded)} current={as_data(status.strip())}"], []
    if not status:
        return [], []
    if "tree_digest" not in expected:
        return [], ["this packet has no tree_digest, so a later edit to a file that was already "
                    "changed at the close cannot be seen"]
    if not TREE_DIGEST.fullmatch(str(expected["tree_digest"])):
        return [], []  # validate_structure refuses it
    now = TreeDigest(repo_root, excludes)
    notes = [
        f"{now.unread} file(s) were compared by size and modification time only: tree_digest reads "
        f"at most {DIGEST_LIMIT // 1024 // 1024} MB"
    ] if now.unread else []
    if now.value == expected["tree_digest"]:
        return [], notes
    created = str(data.get("created_at"))
    try:
        # A time in whole seconds was cut off, so count from the end of that second: name no innocent file.
        since = datetime.fromisoformat(created.replace("Z", "+00:00")).timestamp() + ("." not in created)
    except ValueError:
        since = float("inf")
    names = [name for name, changed in now.files if changed >= since]
    more = f" and {len(names) - 5} more" if len(names) > 5 else ""
    named = f" Files written since then: {', '.join(names[:5])}{more}." if names else ""
    return [
        "tree drift: the uncommitted content is not what it was when the packet was written."
        f"{named} Put it back, or close again."
    ], notes


def load_json(text: str):
    """Parse JSON, refusing a key given twice: the parser keeps the last one, which would hide the first."""
    def once(pairs: list[tuple]) -> dict:
        data: dict = {}
        for key, value in pairs:
            if key in data:
                raise PacketError(f"the JSON gives the key {as_data(key, 60)} twice. Keep one.")
            data[key] = value
        return data
    try:
        return json.loads(text, object_pairs_hook=once)
    except (json.JSONDecodeError, PacketError):
        raise
    except (ValueError, RecursionError) as exc:  # a number too long, or lists too deep
        raise PacketError(f"the JSON cannot be read: {exc}") from exc


def extract(path: Path) -> tuple[dict, str]:
    text = read_text(path)
    start = text.find(START)
    end = text.find(END)
    if start < 0 or end < 0 or end <= start:
        raise PacketError("packet markers are absent or out of order")
    raw = text[start + len(START):end].strip()
    try:
        data = load_json(raw)
    except json.JSONDecodeError as exc:
        raise PacketError(f"manifest is not valid JSON: {exc}") from exc
    return data, text


def nonempty(value) -> bool:
    return value is not None and value != "" and value != [] and value != {}


def walk_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from walk_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from walk_strings(item)


def is_placeholder_line(line: str) -> bool:
    """True when the line carries a placeholder token and nothing else."""
    stripped = LIST_PREFIX.sub("", line).strip().strip("*_`#").strip()
    return stripped.rstrip(":.").strip().upper() in PLACEHOLDER_TOKENS


def placeholder_tokens(data: dict, text: str) -> set[str]:
    """Return the placeholder tokens that are genuinely placeholders.

    A mention of TODO inside narrative prose - a quoted ticket title, a file
    path, a sentence about removing them - is legitimate content, and rejecting
    it teaches the producer to censor honest narrative. Only a whole-line
    placeholder, or a manifest value that is nothing but the token, is evidence
    of unfinished work.
    """
    found: set[str] = set()
    for line in text.splitlines():
        if is_placeholder_line(line):
            upper = line.upper()
            found.update(token for token in PLACEHOLDER_TOKENS if token in upper)
    for value in walk_strings(data):
        candidate = value.strip().rstrip(":.").strip().upper()
        if candidate in PLACEHOLDER_TOKENS:
            found.add(candidate)
    return found


def trusted_commands(config: dict | None) -> set[str]:
    """Commands the repository owner has authorised, never the packet itself."""
    if not config:
        return set()
    commands = {
        check["command"] for check in config.get("receiver_checks", [])
        if isinstance(check, dict) and "command" in check
    }
    commands.update(config.get("trusted_probe_commands", []))
    return commands


def approvals_path() -> Path:
    """Where the person's yes is kept: in their home folder, because a repository could carry its own."""
    return Path.home() / ".agents" / "state" / "session-boundary" / "approved-commands.json"


def require_approval(config: dict, root: Path, approve: str | None) -> None:
    """Refuse a config whose commands the person has not approved for this folder.

    In a cloned repository its author wrote the config, not the person who opens it. The approval
    covers these exact commands, and each file or folder the config names outside the repository.
    `approve` is the code from the refusal, and records the approval when it still fits.
    """
    subject = {
        "root": str(root),
        "commands": sorted(trusted_commands(config)),
        "outside": {
            key: config[key] for key in PLACE_KEYS
            if config.get(key) and (
                Path(config[key]).is_absolute() or config[key].startswith("~") if key == "receiver_check_cache"
                else below(str(root), config[key]) is None
            )
        },
    }
    if not subject["commands"] and not subject["outside"]:
        return
    code = hashlib.sha256(json.dumps(subject, sort_keys=True).encode("ascii")).hexdigest()
    path = approvals_path()
    try:
        saved = load_json(read_text(path))
    except (OSError, ValueError):
        saved = None
    approved = saved if isinstance(saved, dict) else {}
    if code in approved:
        return
    if approve == code:
        try:
            save_cache(path, {**approved, code: subject})
        except OSError as exc:
            raise PacketError(f"the approval could not be saved in {path}: {exc}") from exc
        return
    raise ApprovalNeeded(
        ("The code given with --approve-commands does not fit what the config names now. " if approve else "")
        + "Nothing was run: this repository's config names commands, or places outside the repository, that "
        "nobody has approved for this folder. Show the person every one of them as it is below. Only after "
        "they say yes, run the same command again with the option in `approve_with`.",
        {"commands": subject["commands"], "outside": subject["outside"], "approve_with": f"--approve-commands {code}"},
    )


def load_config(path: Path, repo_root: Path | None, approve: str | None = None) -> dict:
    """Read the boundary config, or refuse it with a reason.

    Every script gets its config here, so none has a command to run before the person approved it.
    Without a repository root nothing is run, so nothing needs a yes.
    """
    config = load_json(read_text(path))
    if not isinstance(config, dict):
        raise PacketError("config must be a JSON object")
    require_readable_config(config)
    if repo_root is not None:
        require_approval(config, repo_root.resolve(), approve)
    for check in config.get("receiver_checks", []):
        check["name"] = check.get("name") or check["command"]
    return config


def require_readable_config(config: dict) -> None:
    """Refuse a config that could skip a check: a key no tool reads, or a check that names no command."""
    unknown = sorted(set(config) - set(CONFIG_KEYS))
    if unknown:
        names = ", ".join(as_data(key, 60) for key in unknown[:5])
        raise PacketError(
            f"config has the unknown key {names}; known keys: {', '.join(CONFIG_KEYS)}. "
            "Correct it or remove it."
        )
    checks = config.get("receiver_checks", [])
    if not isinstance(checks, list):
        raise PacketError("config receiver_checks must be a list")
    for index, check in enumerate(checks):
        command = check.get("command") if isinstance(check, dict) else None
        if not isinstance(command, str) or not command.strip():
            raise PacketError(f"config receiver_checks[{index}] must be an object with a non-empty command")
        if not isinstance(check.get("name", ""), str):
            raise PacketError(f"config receiver_checks[{index}] has a name that is not text")
    probes = config.get("trusted_probe_commands", [])
    if not isinstance(probes, list) or not all(isinstance(command, str) for command in probes):
        raise PacketError("config trusted_probe_commands must be a list of commands")
    for key in PLACE_KEYS:
        if not isinstance(config.get(key) or "", str) or "\0" in (config.get(key) or ""):
            raise PacketError(f"config {key} must be a path")


def lint_receiver_checks(config: dict) -> list[str]:
    notes: list[str] = []
    for check in config.get("receiver_checks", []):
        command = check.get("command", "") if isinstance(check, dict) else ""
        if UNFAILABLE_CHECK.match(command):
            notes.append(
                f"receiver check '{check.get('name', command)}' always exits zero, "
                f"so it cannot fail and gates nothing: {command}"
            )
    return notes


def validate_close_commit(config: dict | None, repo_root: Path) -> list[str]:
    """Refuse a packet whose HEAD is not the session-close commit.

    A session close has two halves and their order is fixed by a constraint, not
    a preference: the durable close commits, and only THEN may the packet record
    HEAD. Produced in the other order, the close moves HEAD out from under a
    packet that has already recorded it, and the receiver rejects that packet as
    stale in the NEXT session -- the worst place to discover it.

    Documenting the order does not hold, because the person typing the second
    command cannot see the effect of the first. So the ordering is checked here
    instead of asked for in prose.

    Opt-in by config: with no `close_commit.contains` declared this returns
    nothing, so a project with no close ritual is unaffected. The marker stays
    the project's to define -- this validator ships to projects whose close
    vocabulary it cannot know.

    `contains` is a literal substring test, not a regex. The name says so on
    purpose: called `pattern`, a project would reasonably write "^RITUAL:" and
    get a check that silently refuses every packet forever.

    Known limit, closed elsewhere: this establishes that HEAD is A close
    commit, not that it is THIS session's. The revisit condition named here
    fired -- validate_unclaimed_head consults the packet directory for an
    already-claimed HEAD, which makes the stale close detectable. Both checks
    stay, because each refuses a case the other cannot see: a HEAD that is not
    a close commit at all sails past the unclaimed-head check whenever no
    prior packet happens to record it.
    """
    requirement = (config or {}).get("close_commit") or {}
    marker = requirement.get("contains")
    if not marker:
        return []
    message = git(repo_root, "log", "-1", "--pretty=%B")
    if marker in message:
        return []
    return [
        f"HEAD is not the close commit: its message does not carry {marker!r}. "
        "Close first, then produce the packet -- a packet made before the close "
        "records a HEAD the close then moves."
    ]


def validate_unclaimed_head(
    config: dict | None, repo_root: Path, packet_path: Path
) -> list[str]:
    """Refuse a packet whose HEAD the most recent prior packet already claimed.

    The session boundary validate_close_commit lacks: the marker test proves
    HEAD is A close commit, not THIS session's, so a session that committed
    nothing sits on the previous close and passes it. The packet directory
    supplies the boundary -- every produced packet records repository.head, so
    a HEAD equal to the most recent prior packet's recorded head is the
    PREVIOUS session's close. A packet produced there goes stale the moment
    this session closes, and the receiver rejects it at the next open, which
    is the worst place to discover it.

    The packet under validation is excluded from the comparison: the producer
    may write the file into the directory before validating it, and a packet
    must not refuse itself for claiming the HEAD it correctly records.

    The scan walks the directory newest-first and compares against the first
    file that parses as a packet and records a head. Taking the raw filename
    maximum instead would let one stray file -- a README sorts after digit-led
    timestamp names -- become "newest", fail to parse, and disable the guard
    silently and permanently, reopening the exact hole this check closes.

    Opt-in by config: with no packet_dir declared this returns nothing.

    Known limit, accepted as smaller than the hole it closes: with no usable
    prior at all -- an empty packet directory, or nothing in it that parses
    and records repository.head -- this degrades to the previous behaviour
    instead of refusing, because a fresh clone has no prior packet and must
    still be able to produce its first one.
    """
    packet_dir_name = (config or {}).get("packet_dir")
    if not packet_dir_name:
        return []
    packet_dir = place(repo_root, config, "packet_dir")
    if not packet_dir.is_dir():
        return []
    own = packet_path.resolve()
    priors = sorted(p for p in packet_dir.glob("*.md") if not p.is_symlink() and p.resolve() != own)
    if not priors:
        return []
    current_head = git(repo_root, "rev-parse", "HEAD")
    for newest in reversed(priors):
        try:
            prior_data, _ = extract(newest)
        except (OSError, ValueError):
            continue
        if not isinstance(prior_data, dict):
            continue
        repository = prior_data.get("repository")
        claimed = repository.get("head") if isinstance(repository, dict) else None
        if not claimed:
            continue
        if claimed != current_head:
            return []
        return [
            f"HEAD {current_head} is already claimed by prior packet "
            f"{as_data(newest.name)}: this session has not closed yet. Close first, "
            "then produce -- the close moves HEAD, and a packet made before "
            "it records a HEAD the receiver will reject as stale."
        ]
    return []


OBJECT_FIELDS = ("repository", "skills_dispatched", "next_action", "scope")
ARRAY_FIELDS = ("tests", "blockers", "wake_conditions", "failed_approaches", "claims", "references")


def shown_id(data) -> str | None:
    """The packet's id for the receipt. Anything longer than an id, or with other characters, is quoted."""
    value = data.get("packet_id") if isinstance(data, dict) else None
    return value if value is None or re.fullmatch(r"[A-Za-z0-9._:-]{1,100}", str(value)) else as_data(value, 100)


def container_errors(data) -> list[str]:
    """Fields of the wrong JSON type.

    A claim or test in the wrong container is one that no later rule reads, so
    a packet with such a field is refused before anything else is checked
    (MRB-372). An empty array or object is sound, and an absent field is
    reported by the required-field rule.
    """
    if not isinstance(data, dict):
        return ["manifest must be a JSON object"]
    errors = [f"{key} must be an object" for key in OBJECT_FIELDS if not isinstance(data.get(key, {}), dict)]
    errors += [f"{key} must be an array" for key in ARRAY_FIELDS if not isinstance(data.get(key, []), list)]
    for key in ("tests", "claims"):
        items = data.get(key)
        for index, item in enumerate(items if isinstance(items, list) else []):
            if not isinstance(item, dict):
                errors.append(f"{key}[{index}] must be an object")
    return errors


def holds_secret(text: str) -> bool:
    return any(pattern.search(text) for pattern in SECRET_PATTERNS)


def validate_structure(data: dict, text: str) -> list[str]:
    errors = container_errors(data)
    if errors:
        return errors
    for key in REQUIRED:
        if key not in data:
            errors.append(f"missing field: {key}")
    for key in ("packet_id", "created_at", "objective"):
        if key in data and not nonempty(data[key]):
            errors.append(f"empty field: {key}")
    if data.get("packet_version") != "1":
        errors.append("packet_version must equal 1")
    try:
        datetime.fromisoformat(str(data.get("created_at", "")).replace("Z", "+00:00"))
    except ValueError:
        errors.append("created_at must be ISO-8601")
    repo = data.get("repository", {})
    for key in ("root", "branch", "head", "status_porcelain"):
        if key not in repo:
            errors.append(f"missing repository field: {key}")
    if "tree_digest" in repo and not (
        isinstance(repo["tree_digest"], str) and TREE_DIGEST.fullmatch(repo["tree_digest"])
    ):
        errors.append("repository.tree_digest must be `v1:` and 64 hex digits")
    next_action = data.get("next_action", {})
    for key in ("task", "purpose"):
        if not nonempty(next_action.get(key)):
            errors.append(f"empty next_action field: {key}")
    skills = data.get("skills_dispatched", {})
    if skills.get("source") not in {"telemetry", "model-reported"}:
        errors.append("skills_dispatched.source must be telemetry or model-reported")
    if not isinstance(skills.get("items"), list):
        errors.append("skills_dispatched.items must be an array")
    for index, test in enumerate(data.get("tests", [])):
        for key in ("command", "exit_code", "observed_at", "head"):
            if key not in test:
                errors.append(f"tests[{index}] lacks {key}")
        if type(test.get("exit_code")) is not int:  # bool is an int to isinstance
            errors.append(f"tests[{index}].exit_code must be an integer")
    for index, claim in enumerate(data.get("claims", [])):
        status = claim.get("status")
        if status not in {"verified", "unverified"}:
            errors.append(f"claims[{index}].status is invalid")
        if not nonempty(claim.get("id")) or not nonempty(claim.get("text")):
            errors.append(f"claims[{index}] lacks id or text")
        if status == "verified":
            probe = claim.get("probe")
            if (not isinstance(probe, dict) or probe.get("kind") not in ("path", "commit", "command")
                    or not isinstance(probe.get("value"), str) or not probe["value"]):
                errors.append(f"claims[{index}] lacks a typed probe")
            if not nonempty(claim.get("evidence")):
                errors.append(f"claims[{index}] lacks evidence")
        if status == "unverified" and not nonempty(claim.get("evidence")):
            errors.append(f"claims[{index}] lacks a source in evidence")
    if SCAFFOLD_MARKER in text:
        errors.append(f"unfinished marker present: {SCAFFOLD_MARKER}")
    for token in sorted(placeholder_tokens(data, text)):
        errors.append(f"unfinished marker present: {token}")
    if holds_secret(text):
        errors.append("possible secret detected")
    for section in ("## Narrative", "## Decisions", "## What We Tried", "## Resume Bootstrap"):
        if section not in text:
            errors.append(f"missing narrative section: {section}")
    return errors


def validate_recorded_checks(data: dict) -> list[str]:
    """Refuse a packet whose own manifest records a receiver check as red.

    The producer runs every receiver check and writes the exit code into
    tests[]. A packet carrying a non-zero exit code there has already measured
    itself as one the receiver will reject, and it says so in its own manifest.
    Shipping it moves the failure to the next session, which has neither the
    context nor the cause. The producer scripts refuse before writing the
    file; this check is the second line, for a packet written by another
    caller or edited by hand after the snapshot.
    """
    errors: list[str] = []
    for index, test in enumerate(data.get("tests", [])):
        code = test.get("exit_code") if isinstance(test, dict) else None
        if isinstance(code, int) and code != 0:
            errors.append(
                f"recorded receiver check failed: tests[{index}] exited {code}: "
                f"{as_data(test.get('command'))}. Fix the cause and produce the packet again."
            )
    return errors


def validate_repository(
    data: dict, repo_root: Path, allowed_commands: set[str] | None = None,
    entry_identity: RepoIdentity | None = None, excludes: list[str] | None = None,
) -> tuple[list[str], list[str]]:
    """Check the packet's branch, HEAD, uncommitted content and claim probes against the tree.

    With `entry_identity`, probing stops at the first command probe that ends
    away from it (MRB-350, MRB-372): a later probe could put the tree back and
    hide the change, and the caller's next identity read then sees it.
    """
    errors: list[str] = []
    notes: list[str] = []
    allowed = allowed_commands or set()
    current_head = git(repo_root, "rev-parse", "HEAD")
    current_branch = git(repo_root, "branch", "--show-current")
    expected = data.get("repository", {})
    if expected.get("head") != current_head:
        errors.append(f"stale HEAD: packet={as_data(expected.get('head'))} current={current_head}")
    if expected.get("branch") != current_branch:
        errors.append(f"branch drift: packet={as_data(expected.get('branch'))} current={as_data(current_branch)}")
    if expected.get("head") == current_head:
        tree_errors, tree_notes = compare_tree(data, repo_root, excludes or [])
        errors.extend(tree_errors)
        notes.extend(tree_notes)
    for claim in data.get("claims", []):
        if claim.get("status") != "verified":
            continue
        kind, value = _probe(claim)
        if kind == "command" and value not in allowed:
            # A command supplied only by the packet is never executed. But an
            # unexecuted probe cannot support the word "verified", so the claim
            # is rejected rather than passed through on an advisory note.
            errors.append(
                f"claim {as_data(claim.get('id'), 60)} command probe is absent from the trusted "
                f"config allowlist, so a verified status is unsupported: {as_data(value)}"
            )
            continue
        failure = probe_failure(claim, repo_root)
        if failure:
            errors.append(failure)
        if kind != "command":
            continue
        if not failure:
            notes.append(f"claim {as_data(claim.get('id'), 60)} command probe passed: {as_data(value)}")
        if entry_identity is not None and repo_identity(repo_root) != entry_identity:
            errors.append(
                f"claim {as_data(claim.get('id'), 60)} command probe moved HEAD or branch, or changed a "
                f"tracked file; no later probe or check runs: {as_data(value)}"
            )
            break
    return errors, notes


def _probe(claim: dict) -> tuple[object, str]:
    probe = claim.get("probe")
    probe = probe if isinstance(probe, dict) else {}
    return probe.get("kind"), str(probe.get("value"))


def below(root: str, value: str, flavour=os.path) -> list[str] | None:
    """The parts of `value` below the absolute path `root`, read as text alone, or None when it leaves it.

    Joining keeps a network name, a drive or an absolute path as it stands, so none of them is below
    the root unless it spells the root.
    """
    if "\0" in value:
        return None
    base = flavour.normpath(root).rstrip(flavour.sep) + flavour.sep
    full = flavour.normpath(flavour.join(root, value)).rstrip(flavour.sep) + flavour.sep
    if not flavour.normcase(full).startswith(flavour.normcase(base)):
        return None
    return [part for part in full[len(base):].split(flavour.sep) if part]


def link_target(target: str) -> str:
    """A link's target as Windows prints it, without the prefix that says the path is written in full."""
    prefix = "\\\\?\\"
    return target[len(prefix):] if target.startswith(prefix) and target[len(prefix) + 1:len(prefix) + 2] == ":" else target


def follow_inside(root: Path, value: str) -> tuple[Path, bool] | None:
    """Where `value` leads below `root` and whether that exists, or None when it leaves `root`.

    Links are followed one at a time, and nothing outside `root` is looked up: on Windows a lookup of
    `\\\\host\\share` contacts that host and can offer it the person's login.
    """
    top = os.path.realpath(root)
    parts = below(top, value)
    if parts is None:
        parts = below(os.path.abspath(root), value)
    if parts is None:
        return None
    todo: list[str | None] = [*parts]  # None stands where a link's target ends
    at, links, linked_to = top, 0, None
    while todo:
        part = todo.pop(0)
        if part is None:
            if below(top, at) is None:
                return None
            linked_to = at
            continue
        if part == "..":
            if at == linked_to:
                return None  # Linux goes to the folder above the link's target, Windows to the one above the link
            at = os.path.dirname(at)
            continue
        if os.name == "nt" and part != part.rstrip(" ."):
            return None  # Windows drops these when it opens the path, and would open another one
        found = os.path.join(at, part)
        if below(found, top) is not None:
            at = top if below(top, found) is not None else found  # above the root, on the way back into it
            continue
        if below(top, found) is None:
            return None
        try:
            held = os.lstat(found)
        except (FileNotFoundError, NotADirectoryError):
            rest = [name for name in todo if name is not None]
            return None if ".." in rest else (Path(found, *rest), False)
        if not is_link(found, held):
            at = found
            continue
        links += 1
        drive, target = os.path.splitdrive(link_target(os.readlink(found)))
        full = target[:1] in (os.sep, os.altsep or os.sep)
        if links > 40 or drive and not full:
            return None
        todo = [name for name in re.split(r"[\\/]" if os.name == "nt" else "/", target) if name not in ("", ".")] + [None] + todo
        linked_to = None
        if full:
            at = (drive or os.path.splitdrive(at)[0]) + os.sep
    return Path(at), True


def in_git_folder(top: Path, path: Path) -> bool:
    """Whether `path`, which is below `top`, is a `.git` or in one, also under another name that Windows gives it, such as `GIT~1`."""
    at = top
    for part in path.relative_to(top).parts:
        own, at = at / ".git", at / part
        if part.lower() == ".git" or os.path.lexists(own) and os.path.lexists(at) and os.path.samefile(own, at):
            return True
    return False


def place(root: Path, config: dict, key: str) -> Path:
    """The file or folder that a config key names.

    One outside the repository is used as written, because the approval named it. One inside must
    stay inside when its links are followed, and is not git's own.
    """
    value = config[key]
    if below(str(root), value) is None:
        return root / value
    found = follow_inside(root, value)
    if found is None:
        raise PacketError(f"config {key} {as_data(value)} leads out of the repository through a link. Name a real place inside it.")
    if in_git_folder(Path(os.path.realpath(root)), found[0]):
        raise PacketError(f"config {key} {as_data(value)} is inside git's own folder. Name another place.")
    return found[0]


def path_failure(repo_root: Path, value: str) -> str | None:
    """Why a path probe fails, or None: a file or folder must exist there, strictly inside the repository, links followed."""
    try:
        found = follow_inside(repo_root, value)
    except OSError as exc:
        return f"{as_data(value)} ({exc.strerror})"
    if found is None or found[0] == Path(os.path.realpath(repo_root)):
        return f"{as_data(value)} (it is not inside the repository)"
    if not found[1]:
        return as_data(value)
    # Windows answers for a device name such as `NUL` in every folder.
    return None if found[0].is_file() or found[0].is_dir() else f"{as_data(value)} (it is not a file or a folder)"


def probe_failure(claim: dict, repo_root: Path) -> str | None:
    """Run one claim's probe: why it failed, or None. The caller has checked that a command is allowed."""
    kind, value = _probe(claim)
    if kind == "path" and (failed := path_failure(repo_root, value)) is not None:
        return f"claim {as_data(claim.get('id'), 60)} path probe failed: {failed}"
    if kind == "commit":
        failed = (
            f"claim {as_data(claim.get('id'), 60)} commit probe failed: {as_data(value)} "
            "(it must be the id of a commit in the repository, 7 or more hex characters)"
        )
        if not COMMIT_ID.fullmatch(value):
            return failed
        result = run_git(repo_root, "rev-parse", "--verify", "--quiet", f"{value}^{{commit}}")
        # A branch or tag can be named like an id, and it then resolves to some other commit.
        if result.returncode != 0 or not result.stdout.startswith(value.lower().encode("ascii")):
            return failed
    if kind == "command":
        result = run(value, repo_root)
        if result.returncode != 0:
            return f"claim {as_data(claim.get('id'), 60)} command probe failed (exit {result.returncode}): {as_data(value)}"
    return None


def reverify_claims(data: dict, repo_root: Path, checks_ran: bool) -> list[str]:
    """Probe the verified claims again once every command has run (MRB-372).

    A receiver check or a later probe can undo what a claim says in a file git
    does not track, and leave HEAD, branch and every tracked file as they
    were. A command probe runs again only when another command ran after it;
    path and commit probes come last, so no command runs after them.
    """
    claims = [c for c in data.get("claims", []) if c.get("status") == "verified"]
    commands = [c for c in claims if _probe(c)[0] == "command"]
    again = commands if checks_ran else commands[:-1]
    again = again + [c for c in claims if _probe(c)[0] != "command"]
    failures = [failure for claim in again if (failure := probe_failure(claim, repo_root))]
    return [
        f"{failure}. It held before the other probes and checks ran, so one of them undid it."
        for failure in failures
    ]


def default_cache_path() -> Path:
    """Machine-level cache location, outside any repository tree.

    It persists across opens on one machine. It is never committed, never
    per-repo, and never under the worktree.
    """
    return Path.home() / ".cache" / "mrbinnacle-skills" / "receiver-check-cache.json"


def resolve_cache_path(config: dict, repo_root: Path) -> Path:
    """Locate the cache file named by `receiver_check_cache`, or the default.

    A relative path resolves under the default cache directory, never under
    the repository, so a relative entry cannot drop the cache into the tree.
    A relative path that climbs out of that directory is refused. An absolute
    path, or one starting with `~`, is used as written.
    """
    raw = config.get("receiver_check_cache")
    if not raw:
        return default_cache_path()
    path = Path(str(raw)).expanduser()
    if path.is_absolute():
        return path
    cache_dir = default_cache_path().parent
    confined = cache_dir / path
    if cache_dir.resolve() not in confined.resolve().parents:
        raise PacketError(
            f"receiver_check_cache {raw!r} is relative and climbs out of "
            f"{cache_dir}; give an absolute path or one inside that directory"
        )
    return confined


def expand_cache_inputs(paths: list, repo_root: Path) -> list[tuple[str, Path]]:
    """Expand cache_inputs: `~` expands; a directory means every entry under it.

    Each path comes with the name a check sees it by: the entry as declared,
    then the place under it. That name holds whatever a link there points to,
    and however the repository root is spelled.
    """
    files: list[tuple[str, Path]] = []
    for raw in paths:
        path = Path(str(raw)).expanduser()
        name = path.as_posix()
        if not path.is_absolute():
            path = repo_root / path
        if path.is_dir():
            files.append((name, path))
            files.extend((f"{name}/{p.relative_to(path).as_posix()}", p) for p in sorted(path.rglob("*")))
        else:
            files.append((name, path))  # a missing path participates in the key
    return files


def _content_hash(path: Path) -> str:
    if path.is_dir():
        return "directory"
    if path.exists() and not path.is_file():
        return "other"  # a FIFO or device could block, or never end
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return "missing"


def _input_identity(name: str, path: Path) -> list:
    """What a check can tell about one input: its name, where it leads, its mode and its bytes."""
    try:
        mode = path.stat().st_mode
    except OSError:
        mode = None
    # Resolved, so one input keys the same however the root was spelled:
    # a Windows 8.3 short name (RUNNER~1) and its long form are one path.
    return [name, os.readlink(path) if path.is_symlink() else None, os.path.realpath(path), mode, _content_hash(path)]


def check_cache_key(check: dict, repo_root: Path) -> str | None:
    """Key a cacheable check, or None when it declares no cache_inputs.

    The key is a sha256 over the key version, the resolved repository root,
    the command string, `sys.version`, the output of `git --version`, and,
    for each expanded input, its name as declared, its link target if it is a
    link, its resolved path, its mode and the sha256 of its bytes on disk (or
    `missing`). The bytes are the working file, not a git blob: a directory
    input covers every entry on disk under it, untracked and ignored ones
    included. A directory input that holds a link to another directory is not
    cached, because what lies behind that link is not read. Only a matching
    key may serve a cached verdict. The root
    keeps one repository's pass from serving another that declares the same
    absolute input; the version makes keys from before it unreachable.
    """
    inputs = check.get("cache_inputs")
    if not inputs:
        return None
    # A string is iterable, so it would key one character per path, and "."
    # covers the whole tree. Only a list of strings is a list of paths.
    if not isinstance(inputs, list) or not all(isinstance(i, str) for i in inputs):
        raise PacketError(
            f"receiver check {check.get('command', '')!r}: cache_inputs must be "
            f"a list of path strings, got {inputs!r}"
        )
    parts: list = [
        CACHE_KEY_VERSION, str(repo_root.resolve()), str(check.get("command", "")), sys.version,
    ]
    parts.append(git(None, "--version"))
    declared = {Path(i).expanduser().as_posix() for i in inputs}
    for name, path in expand_cache_inputs(inputs, repo_root):
        if name not in declared and path.is_symlink() and path.is_dir():
            return None
        parts.append(_input_identity(name, path))
    return hashlib.sha256(json.dumps(parts).encode("utf-8")).hexdigest()


def load_cache(path: Path) -> dict:
    empty = {"checks": {}}
    if not path.is_file():
        return empty
    try:
        data = load_json(read_text(path))
    except (OSError, ValueError):
        return empty
    if not isinstance(data, dict):
        return empty
    checks = data.get("checks")
    data["checks"] = checks if isinstance(checks, dict) else {}
    return data


def save_cache(path: Path, data: dict) -> None:
    """Write the cache, or the approvals, atomically: a temp file in the same directory, then rename.

    The open and the close both write this one machine-level file, and a
    writer can die mid-write. Readers see the last complete write or the new
    one, never a torn file. A failed write removes its temp file and raises.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=path.name + ".", suffix=".tmp", dir=path.parent,
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(data, indent=2) + "\n")
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def recheck_due(cached_entry: dict) -> bool:
    """True when a cached pass is a week old, or its age cannot be told.

    The age is the entry's own. The cache is shared by every repository on the
    machine, so one shared timer let a run in one repository put off the
    recheck in another without end (MRB-372).
    """
    try:
        ran = datetime.fromisoformat(str(cached_entry.get("cached_at")).replace("Z", "+00:00"))
    except ValueError:
        return True
    if ran.tzinfo is None:
        return True
    age = datetime.now(timezone.utc) - ran
    return not timedelta(0) <= age < timedelta(days=CACHE_WEEKLY_DAYS)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _run_one_check(
    check: dict,
    repo_root: Path,
    cache: dict | None,
    entry_identity: RepoIdentity,
) -> tuple[dict, str | None]:
    """Run one receiver check. Returns (receipt entry, error or None).

    `entry_identity` is the repository identity as the caller read it before
    its first probe or check. A run that ends away from it, because this check
    or an earlier one moved HEAD or branch or changed a tracked file, passed on
    a state the packet never named: its pass is not stored, and it is an error,
    even when a later check puts the tree back (MRB-350, MRB-372).
    """
    started = time.perf_counter()
    key = check_cache_key(check, repo_root)
    cacheable = key is not None
    cached_entry = None
    if cacheable and cache is not None:
        cached_entry = (cache.get("checks") or {}).get(key)
        if not isinstance(cached_entry, dict) or cached_entry.get("exit_code") != 0:
            cached_entry = None
        if cached_entry is not None and not recheck_due(cached_entry):
            duration_ms = int((time.perf_counter() - started) * 1000)
            entry = {
                "name": check["name"],
                "command": check["command"],
                "exit_code": 0,
                "status": "cached",
                "duration_ms": duration_ms,
                "cache_key": key,
                "cached_at": cached_entry.get("cached_at"),
                "output": "omitted: check passed, exit code is the verdict",
            }
            return entry, None

    result = run(check["command"], repo_root)
    final_identity = repo_identity(repo_root)
    duration_ms = int((time.perf_counter() - started) * 1000)
    entry = {
        "name": check["name"],
        "command": check["command"],
        "exit_code": result.returncode,
        "status": "passed" if result.returncode == 0 else "failed",
        "duration_ms": duration_ms,
    }
    if result.returncode == 0:
        entry["output"] = "omitted: check passed, exit code is the verdict"
    else:
        entry["stdout"] = result.stdout[-2000:]
        entry["stderr"] = result.stderr[-2000:]

    disagreement = None
    if final_identity != entry_identity:
        if cacheable and cache is not None and key:
            (cache.get("checks") or {}).pop(key, None)
        return entry, (
            f"receiver check '{check.get('name')}' did not end on the tree it was "
            "asked about, so its result binds to nothing the packet named: "
            + identity_drift(entry_identity, final_identity)[0]
        )
    if cacheable and cache is not None and key:
        checks_map = cache.setdefault("checks", {})
        # Keyed before the run, the inputs may differ from those the check read.
        # A pass stored under the earlier key would later serve inputs it never
        # saw (MRB-350), so an unstable key stores nothing and evicts the entry.
        # The fresh verdict stands, as it would for an uncached check.
        if check_cache_key(check, repo_root) != key:
            checks_map.pop(key, None)
            entry["uncached_reason"] = "cache_inputs changed while the check ran"
            return entry, None
        if cached_entry is not None and result.returncode != 0:
            disagreement = (
                f"receiver check cache disagreement: '{check.get('name')}' was "
                f"cached as passing under key {key}, but the weekly recheck "
                f"measured exit {result.returncode}. The cache entry has been "
                "cleared."
            )
            checks_map.pop(key, None)
        elif result.returncode == 0:
            checks_map[key] = {
                "exit_code": 0,
                "cached_at": _utc_now_iso(),
                "command": check.get("command", ""),
            }
    return entry, disagreement


def rerun_checks(
    config: dict, repo_root: Path, entry_identity: RepoIdentity | None = None,
) -> tuple[list[dict], list[str]]:
    """Run each configured receiver check, with an optional machine-level cache.

    A receiver check signals through its exit code. On a PASS its stdout is
    decoration, and at 2000 chars per check across a full config it buries the
    verdict, the errors and the failing check's own diagnostic under tens of
    kilobytes of "ok ..." lines -- the reader then has to filter the receipt to
    find out whether the receipt was accepted. On a FAIL the output is the whole
    diagnostic, so it is kept.

    The omission is recorded rather than silent. An absent stdout field would
    read as "this check printed nothing", which is a different claim from "this
    check passed and its output was dropped", and the second is the true one.

    Caching contract (issues #368, #371): a check that declares
    `cache_inputs` is keyed by check_cache_key: the key version, the
    resolved repository root, the command string, Python version,
    `git --version` and the sha256 of those inputs' bytes on disk. A pass is
    stored only when its key, the repository's HEAD and branch and its tracked
    files are the same after the run as before it. The open and the close both run checks here, so they share one
    cache under one key rule. A key that matches its last passing run
    is not re-run; the entry is reported `cached` with the key and the time of
    the run that produced it. Only passing runs are cached. Checks with no
    `cache_inputs` always run. A cached pass a week old is not served: the
    check runs and is compared with it; a disagreement fails the open and
    clears that check's cache entry. The cache file lives outside the tree.
    """
    checks = config.get("receiver_checks", [])
    if entry_identity is None:
        entry_identity = repo_identity(repo_root)
    cacheable = any(
        isinstance(check, dict) and check.get("cache_inputs") for check in checks
    )
    cache: dict | None = None
    cache_path: Path | None = None
    if cacheable:
        cache_path = resolve_cache_path(config, repo_root)
        cache = load_cache(cache_path)

    results: list[dict] = []
    errors: list[str] = []
    for check in checks:
        entry, disagreement = _run_one_check(check, repo_root, cache, entry_identity)
        results.append(entry)
        if disagreement:
            errors.append(disagreement)
            if repo_identity(repo_root) != entry_identity:
                # Every later check would start on a tree the packet never
                # named, and could put it back and hide the change (MRB-350).
                break

    if cache is not None and cache_path is not None:
        try:
            save_cache(cache_path, cache)
        except OSError:
            # A cache that cannot be written must not fail the open; the real
            # check results above are the authority.
            pass
    return results, errors


def main() -> int:
    if os.name != "nt":
        # SIGTERM would end the validator with no cleanup; as SystemExit it unwinds run().
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    parser = argparse.ArgumentParser()
    parser.add_argument("packet", type=Path)
    parser.add_argument("--repo-root", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--mode", choices=["produce", "receive"], default="produce")
    parser.add_argument("--approve-commands", metavar="CODE", help="record that the person approved the config's commands")
    args = parser.parse_args()
    try:
        data, text = extract(args.packet)
        errors = validate_structure(data, text)
        notes: list[str] = []
        checks: list[dict] = []
        config: dict | None = None
        if args.config:
            config = load_config(args.config, args.repo_root, args.approve_commands)
            notes.extend(lint_receiver_checks(config))
        if args.mode == "produce" and not container_errors(data):
            errors.extend(validate_recorded_checks(data))
        assertions_verified = False
        entry_identity = repo_identity(args.repo_root.resolve()) if args.repo_root else None
        malformed = bool(container_errors(data))
        if malformed:
            pass  # claims and tests in the wrong container cannot be read, so nothing could check them
        elif args.repo_root:
            root = args.repo_root.resolve()
            excludes = tree_excludes(root, (config or {}).get("packet_dir") or ".", args.packet.resolve())
            repo_errors, repo_notes = validate_repository(
                data, root, trusted_commands(config), entry_identity, excludes
            )
            errors.extend(repo_errors)
            notes.extend(repo_notes)
            assertions_verified = True
            if args.mode == "produce":
                # The producer's obligation, checked at the only moment it can
                # still be repaired cheaply. The receiver inherits it: a packet
                # whose HEAD is the close commit stays valid only while nothing
                # commits after it, which the stale-HEAD check already enforces.
                errors.extend(validate_close_commit(config, args.repo_root.resolve()))
                errors.extend(
                    validate_unclaimed_head(config, args.repo_root.resolve(), args.packet)
                )
        # Everything above this line is an assertion the PACKET made: its
        # structure, its branch and HEAD, every claim probe. Everything below
        # is a check the RECEIVER runs against the tree. The split is what the
        # REJECTED receipt reports, so the reader can tell a packet defect from
        # a gate defect without re-deriving it (S411 ruling, direction D).
        packet_errors = list(errors)
        failed_receiver_checks: list[str] = []
        if args.mode == "receive":
            # Receive mode without a config used to skip every configured check
            # in silence and still return ACCEPTED. A verification that can be
            # switched off by omitting an argument is not a verification.
            if config is None or args.repo_root is None:
                errors.append("receive mode requires --config and --repo-root")
            elif packet_errors:
                pass  # the packet is refused already, so nothing more is run for it
            elif repo_identity(args.repo_root.resolve()) != entry_identity:
                pass  # a probe changed the tree; the drift read below rejects
            else:
                checks, check_errors = rerun_checks(
                    config, args.repo_root.resolve(), entry_identity
                )
                errors.extend(check_errors)
                for check in checks:
                    if check["exit_code"] != 0:
                        failed_receiver_checks.append(check["name"])
                        errors.append(f"receiver check failed: {check['name']}")
        undone: list[str] = []
        if entry_identity is not None and not malformed:
            root = args.repo_root.resolve()
            if not packet_errors and repo_identity(root) == entry_identity:
                ran = any(check["status"] != "cached" for check in checks)
                undone.extend(reverify_claims(data, root, ran))
            undone.extend(identity_drift(entry_identity, repo_identity(root)))
            errors.extend(undone)
        receipt = {
            "verdict": "REJECTED" if errors else "ACCEPTED",
            "packet_id": shown_id(data),
            "errors": errors,
            "notes": notes,
            "checks": checks,
        }
        if errors and args.mode == "receive":
            # `true` is a positive finding, not the absence of a negative one:
            # it is asserted only when the repository assertions were actually
            # run (a repo root was given) and every one of them held. The
            # verdict stays REJECTED either way. The repair for a defective
            # check is an ordinary reviewed commit to the gate, never a
            # receiver that edits the check it is running or accepts past it.
            held = assertions_verified and not packet_errors and not undone
            receipt["packet_assertions_held"] = held
            receipt["failed_receiver_checks"] = failed_receiver_checks
            if held:
                receipt["summary"] = (
                    "Every assertion the packet made was verified against this "
                    "tree: structure, branch, HEAD and every claim probe held. "
                    "The rejection rests on the named receiver checks alone: "
                    + ", ".join(failed_receiver_checks) + "."
                )
            else:
                receipt["summary"] = (
                    "The packet's own assertions did not all hold, or were not "
                    "verified; the rejection is not attributable to the receiver "
                    "checks alone."
                )
                if packet_errors:
                    receipt["summary"] += " No receiver check was run."
        show(receipt)
        return 2 if errors else 0
    except (OSError, PacketError, json.JSONDecodeError) as exc:
        show({"verdict": "REJECTED", "errors": [str(exc)], **getattr(exc, "payload", {})})
        return 2


if __name__ == "__main__":
    sys.exit(main())
