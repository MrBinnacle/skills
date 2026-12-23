#!/usr/bin/env python3
"""Find what changed in a tool since you last looked, and which changes touch your own code.

Python 3.10+, standard library only. Sends nothing about you anywhere: it reads local files and,
unless you pass local ones, downloads one public changelog and, where there is one, the public documentation.

  advantage.py delta pi --against ~/my-extensions     list changes since the baseline, yours first
  advantage.py mark pi 3f2a9c1 applied "what and how verified"
  advantage.py mark pi rest irrelevant "why"          settle what is left, except your code and breaking changes
  advantage.py status pi                              what is still open
  advantage.py close pi                               move the baseline forward, once nothing is open
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

RAW = "https://raw.githubusercontent.com/"
SUBJECTS = {
    "pi": ("pi", RAW + "earendil-works/pi/main/packages/coding-agent/CHANGELOG.md"),
    "claude-code": ("claude", RAW + "anthropics/claude-code/main/CHANGELOG.md"),
}
# Release notes leave things out. Documentation says from which version a name works, and on which day something ends.
DOCS = {"claude-code": "https://code.claude.com/docs/llms-full.txt"}
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
DATE = re.compile(r"\b(" + "|".join(MONTHS) + r") (\d{1,2}), (20\d\d)\b")
PAGE = re.compile(r"^# (.+)\n+Source: (\S+)$", re.M)
DISPOSITIONS = ("applied", "test", "deferred", "irrelevant", "redundant", "unsafe")
OPEN = (None, "test")
VERSION = re.compile(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?")
HEADING = re.compile(r"^##\s+\[?v?(" + VERSION.pattern + r")\]?")
SKIP_DIRS = {"node_modules", ".git", "sessions", "__pycache__", "dist", "backups", "missions", "cache"}
SECRET = re.compile(r"auth|secret|token|credential|\.env|\.pem$|\.key$", re.I)
TEXT = {".ts", ".js", ".mjs", ".cjs", ".tsx", ".py", ".sh", ".ps1", ".json", ".md", ".toml", ".yaml", ".yml", ".rs"}

# What someone builds, how their files show it, and how a changelog speaks of it. A change to the kind of
# thing they ship concerns them even when it names nothing in their code.
KINDS = {
    "mod": re.compile(r"\bmods?(?:'s?)?\b", re.I),
    "skill": re.compile(r"\bskills?(?:'s?)?\b", re.I),
    "plugin": re.compile(r"\bplugins?(?:'s?)?\b|\bmarketplaces?\b", re.I),
    "extension": re.compile(r"(?<!IDE )(?<!VS Code )(?<!browser )(?<!Chrome )(?<!file )\bextensions?(?:'s?)?\b(?! (?:such|like) as)", re.I),
}
# Where a change applies, as a changelog says it: a leading "Windows:" or "[VSCode]", or a provider's name.
# The engine works out the first group from the machine. The second group is yours to rule out with --without.
PREFIX = r"^(?:\[[^\]]+\]\s*|[A-Z][\w -]{0,24}:\s+)*"
SURFACES = {
    "windows": re.compile(r"^Windows:"),
    "macos": re.compile(r"^macOS:"),
    "linux": re.compile(r"^Linux:"),
    "cloud": re.compile(r"Bedrock|Vertex|Foundry|Google Cloud|Claude Platform on AWS"),
    "vscode": re.compile(r"^\[VS ?Code\]|^VS ?Code:"),
    "desktop": re.compile(r"Claude Desktop|desktop app"),
    "runner": re.compile(r"^Self-hosted runner:"),
    "web": re.compile(r"^\[Claude Code on the web\]"),
    "remote-control": re.compile(r"^\[?Remote Control[\]:]"),
    "code-review": re.compile(r"^\[Code Review\]"),
    "enterprise": re.compile(r"\bEnterprise\b|\badmins?\b|managed settings|server-managed"),
}
CLOUD_SWITCHES = ("CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY", "CLAUDE_CODE_USE_MANTLE")
BULK = ("deferred", "irrelevant", "redundant")
UNDOES = re.compile(PREFIX + r"(?:Reverted|Removed)\b")
ADDED_IN = re.compile(r"\(added in (" + VERSION.pattern + r")\)")
EMPTY_NOTE = re.compile(r"(?:various |minor |general )?(?:bug ?fixes|fixes|improvements|reliability|performance|stability|and|,|&|\s)+\.?", re.I)


def key(version: str) -> tuple:
    """SemVer order: 3.0.0-beta.2 < 3.0.0-beta.10 < 3.0.0-rc.1 < 3.0.0."""
    core, _, pre = version.partition("-")
    parts = tuple((0, int(p), "") if p.isdecimal() else (1, 0, p) for p in pre.split(".")) if pre else ()
    return (*map(int, core.split(".")), pre == "", parts)


def state_file(subject: str) -> Path:
    root = os.environ.get("BINNACLE_STATE_DIR")
    base = Path(root) if root else Path.home() / ".agents" / "state" / "binnacle-advantage"
    return base / f"{subject}.json"


def load(subject: str) -> dict:
    path = state_file(subject)
    if not path.is_file():
        return {"subject": subject, "baseline": None, "changes": {}, "history": []}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        sys.exit(f"The record at {path} is not valid JSON ({error}). Nothing was changed. Repair or move it.")


def save(record: dict) -> Path:
    """Replace the record in one step, so an interrupted run leaves the old one whole."""
    path = state_file(record["subject"])
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as out:
            json.dump(record, out, indent=1, ensure_ascii=False)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return path


def installed(subject: str) -> str | None:
    command = shutil.which(SUBJECTS.get(subject, (subject,))[0])
    if not command:
        return None
    try:
        done = subprocess.run([command, "--version"], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = VERSION.search(done.stdout + done.stderr)
    return found.group() if found else None


def read_source(source: str) -> str:
    """Text from a file or an https URL. Raises OSError (URLError is one) or ValueError (a bad decode)."""
    if source.startswith("https://"):
        # Some hosts refuse Python's default client name, so say what this is.
        with urllib.request.urlopen(urllib.request.Request(source, headers={"User-Agent": "binnacle-advantage"}), timeout=60) as reply:
            return reply.read().decode("utf-8")
    return Path(source).expanduser().read_text(encoding="utf-8-sig")


def read_changelog(source: str) -> str:
    try:
        return read_source(source)
    except (OSError, ValueError) as error:
        reason = getattr(error, "reason", None) or error
        fix = ("Download it another way and pass the file with --changelog." if source.startswith("https://")
               else "Pass --changelog with a file that exists, or an https URL.")
        sys.exit(f"Could not read the changelog at {source} ({reason}). {fix} Nothing was changed.")


def parse(text: str) -> list[dict]:
    """One change per top-level bullet. The ID depends on version and wording, not on position."""
    changes, version, section, current = [], None, "", None
    for line in text.splitlines():
        heading = HEADING.match(line)
        if heading:
            version, section, current = heading.group(1), "", None
        elif line.startswith("##"):
            section, current = line.lstrip("# ").strip(), None
        elif version and re.match(r"[-*]\s+\S", line):
            current = {"version": version, "section": section, "text": line[1:].strip()}
            changes.append(current)
        elif current and line[:1] in (" ", "\t") and line.strip():
            current["text"] += " " + line.strip()
        elif not line.strip():
            continue
        else:
            current = None
    for change in changes:
        stable = change["version"] + " " + " ".join(change["text"].split())
        change["id"] = hashlib.sha256(stable.encode()).hexdigest()[:7]
    return changes


def names_in(text: str) -> set[str]:
    """Code names a change mentions that are distinctive enough to search for."""
    names = set()
    for span in re.findall(r"`([^`]+)`", text):
        for name in re.findall(r"[A-Za-z_][\w-]*(?:\.[A-Za-z_]\w*)*", span):
            last = name.split(".")[-1]
            mixed = re.search(r"[a-z][A-Z]|_", last)
            if len(last) >= 6 and mixed:
                names.add(last)
    return names


def due(text: str) -> str | None:
    """The first day still ahead that a text names, within about a year."""
    today, days = datetime.date.today(), []
    for month, day, year in DATE.findall(text):
        try:
            when = datetime.date(int(year), MONTHS.index(month) + 1, int(day))
        except ValueError:
            continue
        if today < when <= today + datetime.timedelta(days=400):
            days.append(when)
    return min(days).isoformat() if days else None


def read_docs(text: str, notes: str, start: str, latest: str) -> tuple[list[dict], int]:
    """What the documentation says and the release notes do not: days when something changes or ends, and names
    tied to a release in this window. A name documented without a version cannot be dated, so it is not found."""
    marks = list(PAGE.finditer(text))
    pages = [(m.group(1), m.group(2), text[m.end(): n.start() if n else len(text)])
             for m, n in zip(marks, [*marks[1:], None])] or [("Documentation", "", text)]
    found, seen = [], set()
    for title, link, body in pages:
        if re.search(r"/(?:changelog|whats-new)\b", link):
            continue  # the notes again
        lead = ""
        for line in body.splitlines():
            plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line).strip(" >|\t").replace("**", "")
            if not plain:
                continue
            item = re.match(r"[*-] ", plain)
            if not item:
                lead = plain if plain.endswith(":") else ""
            said = f"{title}: {lead + ' ' if item and lead else ''}{plain[2:] if item else plain}"
            day = due(plain)
            if day and (link, title, day) not in seen:
                seen.add((link, title, day))
                found.append({"version": latest, "section": day, "text": said, "due": day, "link": link, "key": f"{link or title} {day}"})
            cited = next((v for v in VERSION.findall(plain) if key(start) < key(v) <= key(latest)), None)
            if not cited:
                continue
            fresh = {n for n in names_in(plain if "`" in plain else f"`{plain}`") if n not in notes and n not in seen}
            if fresh:
                seen |= fresh
                found.append({"version": cited, "section": "", "text": said, "link": link, "key": " ".join(sorted(fresh))})
    for change in found:
        # Named by what it is about, not by its wording, so an edited page does not open a settled change again.
        change["id"] = hashlib.sha256(f"docs {change.pop('key')}".encode()).hexdigest()[:7]
        change["source"] = "docs"
    return found, len(pages)


def scan(paths: list[str], wanted: set[str], skip: Path | None = None) -> dict[str, list[str]]:
    """Where each name appears in your files. Files that look like credentials are never opened.
    The folder in skip (the tool's own record) is never read, so the record cannot count as your code."""
    hits: dict[str, list[str]] = {}
    if not wanted:
        return hits
    skip = skip.resolve() if skip else None
    pattern = re.compile(r"(?<![\w])(" + "|".join(sorted(map(re.escape, wanted), key=len, reverse=True)) + r")(?![\w])")
    for start in paths:
        root = Path(start).expanduser()
        if not root.exists():
            sys.exit(f"--against path not found: {root}")
        walk = [(str(root.parent), [], [root.name])] if root.is_file() else os.walk(root)
        for folder, dirs, files in walk:
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not SECRET.search(d) and Path(folder, d).resolve() != skip]
            for name in files:
                path = Path(folder, name)
                if skip and path.resolve().parent == skip:
                    continue
                if path.suffix not in TEXT or SECRET.search(name) or name.startswith(("CHANGELOG", "package-lock")):
                    continue
                try:
                    if path.stat().st_size > 1_000_000:
                        continue
                    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
                except OSError:
                    continue
                for number, line in enumerate(lines, 1):
                    for found in pattern.findall(line):
                        hits.setdefault(found, []).append(f"{path}:{number}")
    return hits


def builds(paths: list[str]) -> dict[str, str]:
    """What the user ships, with the file that shows it. Other people's changes to these kinds reach them."""
    found: dict[str, str] = {}
    for start in paths:
        root = Path(start).expanduser()
        walk = [(str(root.parent), [], [root.name])] if root.is_file() else os.walk(root)
        for folder, dirs, files in walk:
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not SECRET.search(d)]
            for name in files:
                path = Path(folder, name)
                if name == "SKILL.md":
                    found.setdefault("skill", str(path))
                elif name in ("plugin.json", "marketplace.json") and path.parent.name == ".claude-plugin":
                    found.setdefault("plugin", str(path))
                elif name in ("hooks.json", "package.json"):
                    try:
                        data = json.loads(path.read_text(encoding="utf-8-sig"))
                    except (OSError, ValueError):
                        continue
                    if not isinstance(data, dict):
                        continue
                    if name == "hooks.json" and data.get("modules"):
                        found.setdefault("mod", str(path))
                    elif name == "package.json" and isinstance(data.get("pi"), dict) and data["pi"].get("extensions"):
                        found.setdefault("extension", str(path))
    return found


def rank(change: dict) -> int:
    """What alters behaviour comes first: breaking, then undone or going away, then changed, new, improved, repaired."""
    text = change["text"]
    plain = re.sub(PREFIX, "", text).lower()
    if "reaking" in change.get("section", "") or re.search(r"\(breaking\)|\bBREAKING\b", text) or plain.startswith("breaking"):
        return 0
    if change.get("due"):
        return 1
    if says_nothing(text):
        return 5
    verbs = (("revert", 1), ("remov", 1), ("deprecat", 1), ("chang", 2), ("add", 3), ("improv", 4), ("fix", 5))
    return next((n for verb, n in verbs if plain.startswith(verb)), 3)


def elsewhere(subject: str, without: list[str]) -> dict[str, str]:
    """Surfaces this user does not run, each with how that is known. Detection covers only what a machine shows."""
    out = {name: "you said so" for name in without}
    system = "windows" if sys.platform == "win32" else "macos" if sys.platform == "darwin" else "linux"
    for name in ("windows", "macos", "linux"):
        if name != system:
            out.setdefault(name, f"this machine runs {system}")
    if subject == "claude-code":
        if not any(os.environ.get(switch) for switch in CLOUD_SWITCHES):
            out.setdefault("cloud", "no cloud provider switch is set")
        homes = [Path.home() / folder / "extensions" for folder in (".vscode", ".vscode-server", ".vscode-insiders", ".cursor")]
        if not any(home.is_dir() and any(home.glob("anthropic.claude-code*")) for home in homes):
            out.setdefault("vscode", "the VS Code extension is not installed")
    return out


def surface_of(text: str, subject: str, away: dict[str, str]) -> str | None:
    """The first surface a change names that this user does not run."""
    generic = ("windows", "macos", "linux")
    return next((name for name, pattern in SURFACES.items()
                 if name in away and (subject == "claude-code" or name in generic) and pattern.search(text)), None)


def reopen(record: dict, window: list[dict]) -> list[tuple[dict, dict]]:
    """A later release can undo a change you already acted on. Open that change again, once for each undoing."""
    closed = {c["id"]: c for round_ in record["history"] for c in round_["changes"]}
    known = {**closed, **record["changes"]}
    pairs = []
    for undo in window:
        cited = ADDED_IN.search(undo["text"])
        if not (cited or UNDOES.match(undo["text"])):
            continue
        names = names_in(undo["text"])
        for target in known.values():
            if target["id"] == undo["id"] or target.get("disposition") not in ("applied", "deferred"):
                continue
            if undo["id"] in target.get("undone_by", []) or not names & names_in(target["text"]):
                continue
            if key(target["version"]) != key(cited.group(1)) if cited else key(target["version"]) >= key(undo["version"]):
                continue
            was = f"{target['disposition']}: {target.get('reason', '')}".rstrip(": ")
            target.update(disposition="test", reason=f"{undo['version']} ({undo['id']}) undoes this. Was {was}",
                          on=str(datetime.date.today()), undone_by=[*target.get("undone_by", []), undo["id"]])
            record["changes"][target["id"]] = target
            pairs.append((target, undo))
    return pairs


def says_nothing(text: str) -> bool:
    return bool(EMPTY_NOTE.fullmatch(text.strip()))


def is_open(change: dict) -> bool:
    return change.get("disposition") in OPEN


def show(change: dict, width: int) -> None:
    width = max(width, 1000) if rank(change) <= 1 else width  # never cut a breaking or undone change
    text = change["text"] if len(change["text"]) <= width else change["text"][: width - 3] + "..."
    section = change.get("due") or change["section"]
    label = f"[{section}] " if section else ""
    print(f"  {change['id']}  {change['version'] if change.get('source') != 'docs' or not change.get('due') else 'docs'}  {label}{text}")
    if change.get("link"):
        print(f"           {change['link']}")
    for name, places in change.get("touches", {}).items():
        more = f" (+{len(places) - 2} more)" if len(places) > 2 else ""
        print(f"           touches {name}: {', '.join(places[:2])}{more}")


def delta(args) -> int:
    record = load(args.subject)
    here = args.installed or installed(args.subject)
    start = args.since or record["baseline"] or here
    if not start:
        sys.exit(f"No baseline for {args.subject} and no installed version found. Pass --since X.Y.Z.")
    if args.since and record["baseline"] and key(args.since) > key(record["baseline"]):
        sys.exit(f"The record for {args.subject} starts at {record['baseline']}. Looking only from {args.since} would skip what came "
                 f"between, and close would then count it as seen. Run delta without --since. To start over on purpose, "
                 f"move {state_file(args.subject)} aside first. Nothing was changed.")
    source = args.changelog or record.get("changelog") or SUBJECTS.get(args.subject, (None, None))[1]
    if not source:
        sys.exit(f"No known changelog for {args.subject}. Pass --changelog with a file or an https URL.")
    everything = parse(read_changelog(source))
    if not everything:
        sys.exit(f"No versioned changes found in {source}. Nothing was recorded.")
    latest = max((c["version"] for c in everything), key=key)
    window = [c for c in everything if key(c["version"]) > key(start)]
    notes = [c for c in everything if key(c["version"]) > key(start)]
    for change in everything:
        if day := due(change["text"]):
            change["due"] = day
    # A day still ahead matters whichever release announced it.
    window += [c for c in everything if c.get("due") and key(c["version"]) <= key(start)]
    manual = args.docs or record.get("docs")
    shelf = manual or (DOCS.get(args.subject) if source == SUBJECTS.get(args.subject, (None, None))[1] else None)
    documented = "NOT CHECKED: no documentation given. Pass --docs with a file or an https URL"
    if shelf == "none":
        documented = "NOT CHECKED: turned off with --docs none"
    elif shelf:
        try:
            extra, pages = read_docs(read_source(shelf), "\n".join(c["text"] for c in everything), start, latest)
            window += extra
            documented = (f"read, {pages} page{'s' * (pages != 1)}: {sum(bool(c.get('due')) for c in extra)} with a day still ahead, "
                          f"{sum(not c.get('due') for c in extra)} naming something the notes leave out")
        except (OSError, ValueError) as error:
            documented = f"NOT CHECKED: could not read {shelf} ({getattr(error, 'reason', None) or error})"
    touched = scan(args.against, set().union(*(names_in(c["text"]) for c in window), set()), state_file(args.subject).parent)
    # Matches found against other files describe other code. Keep them only when this run checks nothing new.
    target = sorted(str(Path(a).expanduser().resolve()) for a in args.against)
    keep = not target or target == record.get("against")
    # A change settled in an earlier round stays settled; close moved it into history.
    closed = {c["id"]: c for round_ in record["history"] for c in round_["changes"]}
    for change in window:
        if change["id"] not in record["changes"] and change["id"] in closed:
            change.update({k: closed[change["id"]][k] for k in ("disposition", "reason", "on") if k in closed[change["id"]]})
            continue
        kept = record["changes"].get(change["id"], {})
        change.update({k: kept[k] for k in ("disposition", "reason", "on") if k in kept})
        found = {n: touched[n] for n in sorted(names_in(change["text"])) if n in touched}
        if found or (keep and kept.get("touches")):
            change["touches"] = found or kept["touches"]
        record["changes"][change["id"]] = change
    if target:
        record["against"] = target
    if args.without is not None:
        record["without"] = [] if args.without == ["none"] else args.without
    away = {} if args.all_surfaces else elsewhere(args.subject, record.get("without", []))
    undone = reopen(record, window)
    record.update(baseline=record["baseline"] or start, installed=here, latest=latest)
    if args.changelog:
        record["changelog"] = args.changelog
    if args.docs:
        record["docs"] = args.docs

    ships = builds(args.against)
    pending = [c for c in window if is_open(c)]
    yours = [c for c in pending if c.get("touches")]
    dated = sorted((c for c in pending if c.get("due") and not c.get("touches")), key=lambda c: c["due"])
    others = [c for c in pending if not c.get("touches") and not c.get("due")]
    kinds = {c["id"]: [k for k in ships if KINDS[k].search(c["text"])] for c in others}
    built = [c for c in others if kinds[c["id"]]]
    apart = {c["id"]: surface_of(c["text"], args.subject, away) for c in others if not kinds[c["id"]]}
    rest = [c for c in others if not kinds[c["id"]] and not apart[c["id"]] and c.get("source") != "docs"]
    unsaid = [c for c in others if not kinds[c["id"]] and not apart[c["id"]] and c.get("source") == "docs"]
    far = [c for c in others if apart.get(c["id"])]
    for group, members in (("yours", yours), ("built", built), ("dated", dated), ("docs", unsaid), ("rest", rest), ("elsewhere", far)):
        for change in members:
            record["changes"][change["id"]]["group"] = group
    path = save(record)
    releases = list(dict.fromkeys(c["version"] for c in notes))
    silent = [v for v in releases if all(says_nothing(c["text"]) for c in notes if c["version"] == v)]
    ahead = " (update available)" if here and key(latest) > key(here) else ""
    print(f"{args.subject}: installed {here or 'unknown'}, latest {latest}{ahead}, looking from {start}")
    print(f"{len(window)} changes, {len(window) - len(pending)} already settled, {len(yours)} touch your code"
          + (f", {len(built)} more about what you build ({', '.join(sorted(ships))})" if built else ""))
    if silent:
        print(f"{', '.join(silent)}: the notes do not say what changed. That is not evidence that nothing did.")
    print("\nWHAT THIS RUN CHECKED")
    print(f"  release notes   read, {len(releases)} release{'s' * (len(releases) != 1)}" + (f", {len(silent)} of them silent" if silent else ""))
    print(f"  documentation   {documented}")
    print(f"  your code       {'searched for shared names under ' + ', '.join(args.against) if args.against else 'NOT CHECKED: pass --against'}")
    print("  the software    NOT CHECKED: notes and documentation are what the maker says. Only running old and new shows what it does")
    if undone:
        print("\nOPEN AGAIN: A LATER RELEASE UNDOES SOMETHING YOU SETTLED")
        for target, undo in undone:
            show(target, 400)
            print(f"           undone by {undo['id']} in {undo['version']}: {undo['text'][:300]}")
    if yours:
        print("\nTOUCHES YOUR CODE")
        for change in sorted(yours, key=rank):
            show(change, 400)
    if dated:
        print("\nCOMING ON A DATE")
        for change in dated:
            show(change, 400)
    if built:
        print("\nABOUT WHAT YOU BUILD")
        for kind in sorted(ships):
            print(f"  {kind}: {ships[kind]}")
        for change in sorted(built, key=rank):
            show(change, args.width if rank(change) == 5 else 400)
    if unsaid:
        print("\nIN THE DOCUMENTATION, NOT IN THE RELEASE NOTES")
        for change in sorted(unsaid, key=rank):
            show(change, 400)
    if rest:
        print("\nEVERYTHING ELSE")
        for change in sorted(rest, key=rank):
            show(change, args.width)
    if far:
        print("\nON SURFACES YOU DO NOT RUN (--all-surfaces mixes these back in)")
        for name in dict.fromkeys(apart[c["id"]] for c in far):
            print(f"  {name}: {away[name]}")
        for change in sorted(far, key=rank):
            show(change, args.width)
    print(f"\nRecord: {path}")
    return 0


def mark(args) -> int:
    record = load(args.subject)
    if not args.reason.strip():
        sys.exit("A disposition needs a reason. Nothing was marked.")
    if args.ids in ("rest", "elsewhere"):
        # Settling many at once is for what you read and set aside. Your own code and breaking changes each get a reason.
        if args.disposition not in BULK:
            sys.exit(f"'{args.ids}' settles many changes at once, so it takes only {', '.join(BULK)}. Nothing was marked.")
        idents = [i for i, c in record["changes"].items() if c.get("disposition") is None and c.get("group") != "yours"
                  and rank(c) > 1 and (args.ids == "rest" or c.get("group") == "elsewhere")]
    else:
        idents = args.ids.split(",")
        unknown = [i for i in idents if i not in record["changes"]]
        if unknown:
            sys.exit(f"No such change: {', '.join(unknown)}. Nothing was marked.")
    for ident in idents:
        record["changes"][ident].update(disposition=args.disposition, reason=args.reason, on=str(datetime.date.today()))
    save(record)
    left = sum(map(is_open, record["changes"].values()))
    print(f"{len(idents)} marked {args.disposition}; {left} open" + (". Run status to see them." if left and args.ids in ("rest", "elsewhere") else ""))
    return 0


def status(args) -> int:
    record = load(args.subject)
    if not record["baseline"]:
        print(f"{args.subject}: no record yet")
        return 0
    counts: dict[str, int] = {}
    for change in record["changes"].values():
        counts[change.get("disposition") or "undecided"] = counts.get(change.get("disposition") or "undecided", 0) + 1
    print(f"{args.subject}: baseline {record['baseline']}, seen to {record.get('latest')}; {counts or 'nothing open'}")
    for change in record["changes"].values():
        if is_open(change):
            show(change, 160)
    return 0


def close(args) -> int:
    record = load(args.subject)
    if not record["changes"]:
        sys.exit("Nothing to close. Run delta first.")
    pending = [c for c in record["changes"].values() if is_open(c)]
    if pending:
        sys.exit(f"{len(pending)} changes are still open, so the baseline stays at {record['baseline']}. Run status.")
    record["history"].append({"from": record["baseline"], "to": record["latest"], "on": str(datetime.date.today()),
                              "changes": list(record["changes"].values())})
    record.update(baseline=record["latest"], changes={})
    print(f"{args.subject}: baseline is now {record['baseline']}. Record: {save(record)}")
    return 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    top = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = top.add_subparsers(required=True)

    def add(name, run):
        sub = commands.add_parser(name)
        sub.add_argument("subject", type=lambda s: s if re.fullmatch(r"[a-z0-9][a-z0-9._-]*", s) else sys.exit(
            "Subject must be a short lowercase name such as pi or claude-code."))
        sub.set_defaults(run=run)
        return sub

    sub = add("delta", delta)
    sub.add_argument("--since", type=lambda s: s if VERSION.fullmatch(s) else sys.exit("--since needs a version such as 1.8.0"))
    sub.add_argument("--installed")
    sub.add_argument("--changelog", help="a local file or an https URL")
    sub.add_argument("--docs", help="documentation to compare with the notes: a file, an https URL, or 'none'; remembered")
    sub.add_argument("--against", nargs="*", default=[], help="your own code and settings to check")
    sub.add_argument("--width", type=int, default=180)
    sub.add_argument("--without", type=lambda s: s.split(","), metavar="NAMES",
                     help=f"surfaces you do not run, joined with commas, remembered: {', '.join(SURFACES)}; 'none' clears the list")
    sub.add_argument("--all-surfaces", action="store_true", help="list every change together, whatever surface it names")
    sub = add("mark", mark)
    sub.add_argument("ids", help="one ID, several joined with commas, 'rest' for every undecided change that neither "
                     "touches your code nor is breaking or dated, or 'elsewhere' for those on surfaces you do not run")
    sub.add_argument("disposition", choices=DISPOSITIONS)
    sub.add_argument("reason")
    add("status", status)
    add("close", close)
    args = top.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
