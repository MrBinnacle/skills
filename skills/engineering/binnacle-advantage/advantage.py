#!/usr/bin/env python3
"""Find what changed in a tool since you last looked, and which changes touch your own code.

Python 3.10+, standard library only. Sends nothing about you anywhere: it reads local files and,
unless you pass local ones, downloads the maker's public changelog, documentation and announcements.

  advantage.py delta pi --against ~/my-extensions     list changes since the baseline, yours first
  advantage.py mark pi 3f2a9c1 applied "what and how verified"
  advantage.py mark pi rest irrelevant "why"          settle what is left, except your code and breaking changes
  advantage.py status pi                              what is still open
  advantage.py show pi 3f2a9c1                        all of one change, with nothing cut short
  advantage.py close pi                               move the baseline forward, once nothing is open
"""
from __future__ import annotations

import argparse
import copy
import datetime
import difflib
import gzip
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ElementTree
from email.utils import parsedate_to_datetime
from pathlib import Path

RAW = "https://raw.githubusercontent.com/"
SUBJECTS = {
    "pi": ("pi", RAW + "earendil-works/pi/main/packages/coding-agent/CHANGELOG.md"),
    "claude-code": ("claude", RAW + "anthropics/claude-code/main/CHANGELOG.md"),
}
# Release notes leave things out. Documentation says from which version a name works, and on which day something ends.
# A model can be retired, and a service changed, with no release of the tool at all, so those pages count too.
DOCS = {"claude-code": ("https://code.claude.com/docs/llms-full.txt",
                        "https://platform.claude.com/docs/en/about-claude/model-deprecations.md",
                        "https://platform.claude.com/docs/en/release-notes/overview.md")}
# The maker's product announcements, by its own labels: everything about this tool, and everything it is ending.
# Its RSS feed is not used: on 2026-12-23 it left out the notice that the advisor turns off, which these pages carry.
NEWS = {"claude-code": ("https://claude.com/changelog?product=claude-code", "https://claude.com/changelog?stage=deprecated")}
POST = re.compile(r'>([A-Z][a-z]{2}) (\d{1,2}), (20\d\d)</span><h\d[^>]*><a href="([^"]+)">(.*?)</a>', re.S)
RECENT = 60  # days of announcements a run lists
ENDS = re.compile(r"\b(?:turn(?:s|ed|ing)? off|deprecat\w+|retir\w+|remov\w+|shut(?:s|ting)? down|discontinu\w+|no longer|sunset\w*)\b", re.I)
MODEL = re.compile(r"\bclaude-[a-z]+-\d+(?:-\d+)*\b")
# How a dated ending is worded. A new wording is the same event only when the rest of the sentence is the same and it
# claims no new kind of ending: "deprecated and turns off" may become "switched off", but never "removed".
OFF = re.compile(r"\b(?:turn|switch|shut)\w*\s+(?:off|down)\b", re.I)
KIND = {"off": r"off", "deprecated": r"deprecat\w+", "retired": r"retir\w+", "removed": r"remov\w+", "discontinued": r"discontinu\w+", "sunset": r"sunset\w*"}
SMALL = {"a", "an", "the", "is", "are", "was", "were", "be", "been", "being", "will", "this", "that", "these", "those"}
CODE = re.compile(r"``.+?``|`[^`]+`")
FENCE = re.compile(r"(\s*)(`{3,}|~{3,})(.*)")
FRONT = re.compile(r"\A---\ntitle: (.+)\nurl: (\S+)\n(?:.*\n)*?---\n")
# Words that put a name in the past. "It replaces the `advisor` tool" records a finished move; it does not call the advisor.
LEFT = r"(?:replac(?:es|ed|ing)|instead of|rather than|no longer (?:us|call|need)\w*|formerly|(?:moved|migrated) (?:off|from|away from)|stopped using|supersed(?:es|ed)|retired|removed|dropped)"
GONE = r"(?:is|was|were|are|has been|have been) (?:\w+ )?(?:replaced|retired|removed|superseded|dropped|gone|no longer)"
PAST = " (says it was replaced)"
LOOSE = " (no sign that this tool gets it)"
FLAG = re.compile(r"(?<![\w-])--[a-z][a-z0-9]*(?:-[a-z0-9]+)*(?![\w-])")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
SHORT = [month[:3] for month in MONTHS]
MONTH = "(" + "|".join(f"{month[:3]}(?:{month[3:]})?" for month in MONTHS) + r"|Sept)\.?"
NTH = r"(\d{1,2})(?:st|nd|rd|th)?"
# January 31, 2027 or Jan 31 2027; 31 January 2027; 01/31/2027 or 31/01/2027; 2027-01-31, but not the end of a longer name such as model-2027-01-31.
DATE = re.compile(rf"\b{MONTH}\s+{NTH},?\s+(20\d\d)\b|\b{NTH}\s+{MONTH},?\s+(20\d\d)\b|(?<![\w-])(20\d\d)-(\d\d)-(\d\d)(?![\d-])"
                  r"|(?<![\w/])(\d{1,2})/(\d{1,2})/(20\d\d)(?![\w/])", re.I)
PAGE = re.compile(r"^# (.+)\n+Source: (\S+)$", re.M)
# How a server words an error or a sign-in page. It only raises a doubt: what decides is the last good reading, where there is one.
TROUBLE = re.compile(r"\b(?:unavailable|not found|bad gateway|gateway time-?out|internal (?:server )?error|too many requests|access denied|forbidden|unauthori[sz]ed"
                     r"|(?:sign|log)(?:ged)? ?in|try (?:\w+ ){0,4}again|maintenance|(?:unable|failed) to (?:retrieve|load|fetch)|could not be (?:loaded|retrieved|found)"
                     r"|are (?:a )?human|enable javascript)\b", re.I)
DISPOSITIONS = ("applied", "test", "deferred", "irrelevant", "redundant", "unsafe")
OPEN = (None, "test")
VERSION = re.compile(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?")
# Some notes name a release by two numbers. That counts only when nothing but a date follows, so "2.0 highlights" is no release.
HEADING = re.compile(r"^#{1,3}\s+\[?v?(" + VERSION.pattern + r"|\d+\.\d+(?=\]?(?:\([^)\s]*\))?\s*[-\u2013\u2014(,:/]?\s*(?:$|(?i:" + DATE.pattern + r"))))\]?")
# Any other heading that holds a version, or nothing but a number. It can be a release or only a part of one, and nothing in the text settles which.
NUMBERED = re.compile(r"(?<!\d)(?<!\d\.)(" + VERSION.pattern + r"|\d+\.\d+)(?!(?!rc|alpha|beta|[ab]\d)[\w%]|\.\d|\s+(?:x|[mnµ]?s|sec\w*|[kmg]i?b|times|percent)\b)|^#+[\W_]*(?:(?:version|release)\W+)?v?\.?(\d{1,3})\W*$", re.I)
ALONE = re.compile(r"v?\.?(?:" + VERSION.pattern + r"|\d+\.\d+)(?:rc\d*|[ab]\d+)?[ ./,-]*(?:(?:" + DATE.pattern + r")[ ./,-]*)?", re.I)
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
# A heading, and an entry, that says it breaks something. Doubt counts as yes: the entry stays open until someone gives a reason.
BREAKING = re.compile(r"(?<!non-)(?<!non )\b(?:breaking|incompatible|major changes)\b", re.I)
BREAKS = re.compile(r"(?<!non-)(?<!non )\bbreaking(?:[-\s]+changes?\b|[*_\s]*[:)\]])|(?:^\W*|:\s+|[(\[*_])breaking\b"
                    r"|(?-i:\bBREAKING\b)|\bbackwards?[-\s]incompatible\b", re.I)
# An entry that says something goes away: as its first word, after a label or in a later sentence, or said of the thing.
GOES = re.compile(r"(?:^|[:;.\u2013\u2014][*_]{0,3}\s+)[\W_]{0,40}(?:(?:we|have|has|now)(?:['\u2019]ve)?\s+)*(?:remov(?:e[ds]?|ing|al)|deleted|revert(?:s|ed)?|deprecat\w+|drop(?:s|ped|ping)?|discontinu\w+)\b", re.I)
ENDED = re.compile(r"\b(?:has|have|is|are|was|were|will be)\s+(?:(?:been|now)\s+)*(?:removed|deleted|dropped|deprecated|discontinued|retired)\b|\bwe(?:['\u2019]ve| have)? (?:removed|dropped)\b"
                   r"|\bno longer (?:support|available|accept|allow|work|run|exist|includ)\w*|\bdrop(?:s|ped|ping)?\b[^.]{0,30}\bsupport\b|\bend(?:s|ed|ing)? (?:of )?(?:support|life)\b", re.I)
UNREAD = "No notes could be read under this release"
BULK = ("deferred", "irrelevant", "redundant")
UNDOES = re.compile(PREFIX + r"(?:Reverted|Removed)\b")
ADDED_IN = re.compile(r"\(added in (" + VERSION.pattern + r")\)")
EMPTY_NOTE = re.compile(r"(?:various |minor |general )?(?:bug ?fixes|fixes|improvements|reliability|performance|stability|and|,|&|\s)+\.?", re.I)


def key(version: str) -> tuple:
    """SemVer order: 3.0.0-beta.2 < 3.0.0-beta.10 < 3.0.0-rc.1 < 3.0.0."""
    core, _, pre = version.partition("-")
    parts = tuple((0, int(p), "") if p.isdecimal() else (1, 0, p) for p in pre.split(".")) if pre else ()
    return (*map(int, (core.split(".") + ["0", "0"])[:3]), pre == "", parts)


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


def code_lines(lines: list[str]) -> tuple[set[int], str]:
    """The lines that stand in a code block, and what is unsure about them, or nothing. A block with no end is not one: its
    lines are read as notes, so it cannot hide the releases after it."""
    def walk(strict: bool) -> tuple[set[int], list[int], bool]:
        inside, unclosed, at, ended = set(), [], 0, True
        while at < len(lines):
            opened = re.match(r"\s*(?:(?:[-*+]|\d+[.)])\s+)*(`{3,}|~{3,})(.*)", lines[at])
            if opened and "`" not in opened[2]:
                end, after = next(((n, m[3].strip()) for n in range(at + 1, len(lines))
                                   if (m := FENCE.match(lines[n])) and m[2].startswith(opened[1])), (None, ""))
                # Another block that opens inside this one shows that the end was left out.
                if end and not after and not (strict and any(map(HEADING.match, lines[at + 1:end]))):
                    inside.update(range(at + (FENCE.match(lines[at]) is None), end + 1))
                    at = end
                else:
                    unclosed.append(at + 1)
                    ended = ended and end is not None
            at += 1
        return inside, unclosed, ended

    inside, unclosed, ended = walk(False)
    if not ended:  # one end is missing somewhere, so a block that holds a release may be two halves of others
        inside, unclosed, _ = walk(True)
    hidden = [found[1] for n in sorted(inside) if (found := HEADING.match(lines[n]))]
    said = [f"{', '.join(hidden[:3])} stands in a code block, so it was not read as a release"] if hidden else []
    if unclosed:
        said.append(f"the code block at line {unclosed[0]} has no end, so it was read as notes")
    return inside, "; ".join(said)


def number_in(line: str) -> str | None:
    """The highest version a heading holds, leaving out addresses and tags."""
    return max((a or b for a, b in NUMBERED.findall(re.sub(r"\]\([^)]*\)|<[^>]*>", " ", line))), key=key, default=None)


def above(text: str) -> str | None:
    """What stands before the first heading with a version, when it is more than a title and an introduction: the newest
    changes are usually there, and no release claims them. Its heading, or its first line."""
    named = None
    for line in re.sub(r"<!--(?:(?!<!--).)*?-->", "", text, flags=re.S).splitlines():
        said = line.strip()
        if re.match(r"#", said) and (HEADING.match(said) or number_in(said)):
            return None
        if re.match(r"##", said) or len(said.split()) < 7 and re.match(r"[\W_]*(?:\w+\s+)?v?\d+\.\d+", said):
            named = said
        elif re.search(r"\w", said) and (named or re.match(r"[-*+]\s+(?!.*\]\()", said)):
            return " ".join((named or said).strip("#*_`-+ ").split())[:60]
    return None


def parse(text: str) -> list[dict]:
    """One change per top-level bullet and per paragraph that is not in one, so notes written as prose are read too. A
    paragraph that only introduces what follows, such as **Breaking:**, is a heading. One that comes right after another adds
    to it, and so does a plain one under a bold one: nothing shows that the first has ended. A code block is part of the
    change it follows. A release with nothing under its
    heading is one change that says so. What stands under a heading that may be a later release than the one it is in keeps
    that number as "unsure". The ID depends on version and wording, not on position."""
    changes, version, trail, current, prose, gap, depth, led, level = [], None, [], None, False, False, 3, False, 0
    heads: dict[tuple, list[str]] = {}
    maybe: list[tuple[str, int]] = []  # the open headings that may be a later release, and their level
    unsure = None
    lines = text.splitlines()
    code, _ = code_lines(lines)
    for n, line in enumerate(lines):
        if n in code and not line.strip():
            continue
        alone = False
        if n not in code and version and (late := number_in(line)) and key(late) > key(version):
            if re.match(r" {1,3}#+\s", line):
                line = line.strip()
            elif not re.match(r"\s*(?:[-*+]\s|#)|\s{4}", line) and ALONE.fullmatch(re.sub(r"<[^<>]*>|[^\w\s./,-]|_", " ", line).strip()) and (not lines[n - 1].strip() or line.startswith(("**", "__", "<"))):
                line, alone = f"{'#' * level} {line.strip()}", True  # a version on a line of its own is a heading, whatever its style
        leads = current and prose and not re.search("```|~~~", current["text"]) and re.search(r":[*_\s]*$|^\*\*[^*]+\*\*$", current["text"])
        heading, mark, indent = HEADING.match(line), re.match(r"(##+|#(?=\s))\s*(.*)", line), len(line) - len(line.lstrip())
        bullet = re.match(r"[-*+]\s+\S", line.strip()) and indent <= (depth if current and not prose else 3)  # deeper ones are parts of it
        if heading and version and (alone or "." not in heading[1].partition(".")[2] and len(mark[1]) > level):
            heading = None  # "### 3.10" under "## 5.0.0" is a part of 5.0.0
        if n in code and (not (version or unsure) or current and not leads):
            if current:
                current["text"] += " " + line.strip()
        elif heading:
            version, trail, current, level, maybe, unsure = heading.group(1), [], None, len(mark[1]), [], None
            heads.setdefault((version, None), [])
        elif mark:
            trail, current = [t for t in trail if t[0] < len(mark[1])] + [(len(mark[1]), mark[2].strip("# "))], None
            near = number_in(line)
            title = near and re.search(re.escape(near) + r"(?:[ab]\d+|rc\d*)?(?:\W*$|\s*[^\w\s])", line)
            # Sections can stand at the level of their release, so only a heading that reads as another release's title ends it. "Fixed since 4.9" is none.
            ends = title and not re.search(r"\b(?:since|from|before|after|than|until|for|with)\s+v?" + re.escape(near), line, re.I)
            maybe = [m for m in maybe if m[1] < len(mark[1]) or m[1] == len(mark[1]) and not ends]
            if near and (not version or key(near) > key(version)):
                maybe.append((near, len(mark[1])))
            unsure = max((number for number, *_ in maybe), key=key, default=None)
            if version or unsure:
                heads.setdefault((version or unsure, unsure), []).append(trail[-1][1])
        elif not line.strip():
            gap = True
            continue
        elif not (version or unsure) or n not in code and not re.search(r"\w", re.sub(r"<[^>]*>|^\[[^\]]+\]:.*", "", line)):
            current = None  # a rule, a comment, an anchor or a link target
        elif current and n not in code and (indent and not bullet or not (gap or bullet or re.fullmatch(r"\*\*[^*]+\*\*:?", line.strip()))):
            current["text"] += " " + line.strip()
        else:
            if leads:
                kind = 7 if current["text"].endswith(("**", "**:")) else 8
                # It replaces the last of its own kind. A bold one also replaces a plain one, unless that says breaking.
                own = [at for at, t in enumerate(trail) if t[0] == kind] or [at for at, t in enumerate(trail) if t[0] == 8 and not BREAKING.search(t[1])]
                trail = trail[:own[-1] if own and not led else len(trail)] + [(kind, current["text"].strip("*_: "))]
                changes.pop()
            led = bool(leads)
            current = {"version": version or unsure, "section": " / ".join(title for _, title in trail), "text": line.strip()[1 if bullet else 0:].strip()}
            if unsure:
                current["unsure"] = unsure
            prose, depth = not bullet, indent
            changes.append(current)
        gap = False
    told = {(change["version"], unsure) for change in changes for unsure in (None, change.get("unsure"))}
    changes += [{"version": version, "section": "", "text": "; ".join([UNREAD, *titles]), **({"unsure": unsure} if unsure else {})}
                for (version, unsure), titles in heads.items() if (version, unsure) not in told]
    for change in changes:
        # The number it may belong to, so a later correction of the heading does not make it another change.
        stable = change.get("unsure", change["version"]) + " " + " ".join(change["text"].split())
        change["id"] = hashlib.sha256(stable.encode()).hexdigest()[:12]
    # Notes can print one change twice, under Breaking and under Features. It is one change, and each copy keeps both headings.
    under: dict[str, dict[str, None]] = {}
    for change in changes:
        under.setdefault(change["id"], {})[change["section"]] = None
    for change in changes:
        change["section"] = "; ".join(filter(None, under[change["id"]]))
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
        if len(span) >= 8 and re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)+:?", span):  # a setting or header such as allowed-tools
            names.add(span.rstrip(":"))
        names |= set(FLAG.findall(span))
    # A model's name, and the same name without its release day, which is how code often writes it.
    for model in MODEL.findall(text):
        names |= {model, re.sub(r"-\d{8}$", "", model)}
    return names


def sought(change: dict) -> set[str]:
    """Every name to look for in your files because of this change, the ones in its heading too."""
    return names_in(f"{change['section']} {change['text']}") | set(change.get("names", [])) | feature_in(change)


def feature_in(change: dict) -> set[str]:
    """The plain word a page is about, when the page says that thing ends. `advisor` looks like no code name."""
    word = change.get("link", "").rstrip("/").rsplit("/", 1)[-1]
    if change.get("due") and re.fullmatch(r"[a-z]{6,}", word) and ENDS.search(change["text"]) and re.search(rf"\b{word}\b", change["text"], re.I):
        return {word}
    return set()


def due(text: str) -> str | None:
    """The first day still ahead that a text names, within about a year."""
    today, days = datetime.date.today(), []
    # "Not sooner than" is a promise that nothing happens before that day, not a day when something does.
    for found in DATE.finditer(re.sub(rf"\bnot (?:sooner|before|earlier) than (?:{DATE.pattern})", "", text, flags=re.I)):
        one, two, three = filter(None, found.groups())
        # 03/04/2027 can be either order, so both days count and the earlier one still ahead is named.
        for year, month, day in ([(one, two, three)] if len(one) == 4 and one.isdigit() else [(three, one, two), (three, two, one)] if "/" in found[0]
                                 else [(three, two, one) if one.isdigit() else (three, one, two)]):
            try:
                when = datetime.date(int(year), int(month) if month.isdigit() else SHORT.index(month[:3].title()) + 1, int(day))
            except ValueError:
                continue
            if today < when <= today + datetime.timedelta(days=400):
                days.append(when)
    return min(days).isoformat() if days else None


def doubt(text: str) -> str:
    """Why a source cannot be counted as documentation that was read, or nothing. A server can send its error page or its
    sign-in page as if all were well, and a web page can be an empty shell."""
    if FRONT.match(text) or PAGE.search(text):
        return ""
    lines = text.splitlines()
    code, _ = code_lines(lines)
    if re.search(r"<(?:!doctype html|html|head|body)\b", "\n".join(line for n, line in enumerate(lines) if n not in code)[:2000], re.I):
        return "is a web page, not a text file"
    if re.match(r'\s*\{\s*"', text):
        return "is data, not a text file"
    return "holds almost no text" if len(text.split()) < 20 else ""


def pages_in(text: str) -> list[tuple[str, str, str]]:
    """Title, link and body of each documentation page. Pages that repeat the release notes are left out."""
    alone = FRONT.match(text)
    marks = list(PAGE.finditer(text))
    pages = [(alone.group(1), alone.group(2), text[alone.end():])] if alone else [
        (m.group(1), m.group(2), text[m.end(): n.start() if n else len(text)])
        for m, n in zip(marks, [*marks[1:], None])] or [("Documentation", "", text)]
    return [page for page in pages if not re.search(r"/(?:changelog|whats-new)\b", page[1])]


def unlike(text: str, readings: list[dict]) -> str:
    """Why a text may not be the documentation that this source held before, or nothing. An error page can be ordinary
    text of any length and wording, so it is compared with the last good readings. Real pages that were edited, added,
    removed or renamed keep a page or a statement. A complete rewrite keeps neither and has to be accepted by name."""
    pages = {link or title: {"title": title, "body": body} for title, link, body in pages_in(text)}
    marked = bool(FRONT.match(text) or PAGE.search(text))
    said = lambda some: {part for page in some.values() for _, line in statements(page["body"])
                         for part in re.split(r"(?<=[.!?])\s+", line) if len(part.split()) > 2 and "\u00a9" not in part}
    opening = " ".join(f"{page['title']} {next((line for _, line in statements(page['body'])), '')}" for page in pages.values()) if marked else text
    trouble = len(text.split()) < 200 and bool(TROUBLE.search(opening))
    for link, page in pages.items() if marked else []:  # one page of several can answer with an error
        before = [said({0: old[link]}) for old in readings if link in old]
        if len(page["body"].split()) < 200 and TROUBLE.search(page["body"]) and any(before) and not any(had & said({0: page}) for had in before):
            return f"has a page, {page['title']}, that reads like an error or sign-in message and holds nothing of its last good readings"
    if marked and not trouble:  # an error page does not name documentation pages and their addresses
        return ""
    if not readings:
        return "reads like an error or sign-in message" if trouble else ""
    for old in readings:
        before, now = said(old), said(pages)
        lines = [{line.strip() for page in some.values() for line in page["body"].splitlines() if line.strip()} for some in (old, pages)]
        if 10 * len(before) < len(lines[0]):  # lists, and languages without spaces: few statements, so the lines decide
            if lines[0] <= lines[1] if trouble else 2 * len(lines[0] & lines[1]) >= len(lines[0]):
                return ""
            continue
        same = len(before & now)
        if same and (2 * same >= len(before) or 2 * same > len(now) and not trouble):
            return ""
        words, had = text.split(), " ".join(page["body"] for page in old.values()).split()
        if trouble or set(old) != {"Documentation"}:  # it named its pages before, and this text names none
            continue
        if same and 3 * len(words) >= len(had) or len(had) < 2000 and difflib.SequenceMatcher(None, had, words, autojunk=False).ratio() >= 0.5:
            return ""
    return "reads like an error or sign-in message and holds little of its last good reading" if trouble else "holds little or nothing of its last good reading"


def statements(body: str) -> list[tuple[str, str]]:
    """Each line that says something, in order, with the heading above it. Prose loses only its layout: spacing,
    bold marks and where a link points. Code keeps every character, because `--foo bar` and `--foobar` differ."""
    said, heading, fence = [], "", None
    for line in body.splitlines():
        mark = FENCE.match(line)
        if fence:
            if mark and mark[2].startswith(fence[2]) and not mark[3].strip():
                fence = None
            elif line.strip():
                said.append((heading, line.removeprefix(fence[1]).rstrip()))
            continue
        if mark and "`" not in mark[3]:
            fence = mark
            continue
        spans: list[str] = []
        plain = CODE.sub(lambda span: spans.append(span[0]) or f"\0{len(spans) - 1}\0", line)
        plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", plain).replace("**", "")
        plain = " ".join(re.sub(r"\s*\|\s*", " | ", plain).split())
        plain = re.sub("\0(\\d+)\0", lambda n: spans[int(n[1])], plain)
        if re.match(r"#+ ", plain):
            heading = plain.lstrip("# ")
        if re.search(r"\w", plain):
            said.append((heading, plain))
    return said


def differences(old: list[tuple[str, str]], new: list[tuple[str, str]]) -> dict[str, list[str]]:
    """What the page now says, no longer says, and says in another place. Two values that trade places are a change."""
    came, went = [], []
    for tag, a, b, c, d in difflib.SequenceMatcher(None, [line for _, line in old], [line for _, line in new], autojunk=False).get_opcodes():
        if tag != "equal":
            went += old[a:b]
            came += new[c:d]
    left, moved, now = [line for _, line in went], [], []
    for heading, line in came:
        if line in left:
            left.remove(line)
            moved.append(f"{heading}: {line}" if heading and heading not in line else line)
        else:
            now.append(line)
    return {"Now says": now, "No longer says": left, "Moved": moved}


def snapshot(subject: str, waiting: bool = False) -> Path:
    return state_file(subject).with_name(f"{subject}.docs{'.next' if waiting else ''}.gz")


def read_snapshot(path: Path) -> dict:
    """The kept reading of each source. Empty when there is none yet or it is damaged."""
    try:
        with gzip.open(path, "rt", encoding="utf-8") as reading:
            return json.load(reading)["sources"]
    except (OSError, EOFError, ValueError, KeyError, TypeError):
        return {}


def readings(subject: str) -> tuple[dict, dict]:
    """What each source said at the last close, and what it said in the last good reading since."""
    return read_snapshot(snapshot(subject)), read_snapshot(snapshot(subject, waiting=True))


def write_snapshot(path: Path, sources: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with gzip.open(temporary, "wt", encoding="utf-8", compresslevel=6) as out:
        json.dump({"sources": sources}, out, ensure_ascii=False)
    os.replace(temporary, path)


def compare_docs(subject: str, texts: dict[str, str], latest: str) -> tuple[list[dict], str]:
    """Statements that changed since the reading kept at the last close, with or without a version or a day in them.
    Each source has its own kept reading, so one that could not be read this time does not reset the others."""
    kept, waiting = readings(subject)
    found, first, days = [], [], []
    for source, text in texts.items():
        now = {link or title: {"title": title, "body": body} for title, link, body in pages_in(text)}
        waiting[source] = {"on": str(datetime.date.today()), "pages": now}
        if source not in kept:
            first.append(source)
            kept[source] = waiting[source]
            continue
        before = kept[source]["pages"]
        days.append(kept[source]["on"])
        for link in sorted(now.keys() | before.keys()):
            if now.get(link) == before.get(link):
                continue
            changed = differences(*(statements(side.get(link, {}).get("body", "")) for side in (before, now)))
            state = "New page. " if link not in before else "Page removed. " if link not in now else ""
            if not state and not any(changed.values()):
                continue
            weigh = lambda line: (not ENDS.search(line), not names_in(line if "`" in line else f"`{line}`"))
            parts = [f"{verb}: " + " / ".join(sorted(some, key=weigh)[:3]) + (f" (+{len(some) - 3} more)" if len(some) > 3 else "")
                     for verb, some in changed.items() if some]
            found.append({"version": latest, "section": "", "source": "page", "from": source, "link": link if link.startswith("https://") else "",
                          "text": f"{(now.get(link) or before[link])['title']}: {state}{' '.join(parts)}".strip(), "lines": changed,
                          "names": sorted(set().union(*(names_in(line) for some in changed.values() for line in some), set())),
                          "id": hashlib.sha256(f"page {link} {state} {json.dumps(changed)}".encode()).hexdigest()[:12]})
    if first:
        write_snapshot(snapshot(subject), kept)
    write_snapshot(snapshot(subject, waiting=True), {**kept, **waiting})
    notes = []
    if days:
        notes.append(f"compared with the reading of {min(days)}: {len(found)} page{'s' * (len(found) != 1)} changed")
    if first:
        notes.append(("first reading of " + ", ".join(first) if days else "first reading")
                     + ", so earlier rewording cannot be seen. The next run shows what changed after it")
    return found, "; ".join(notes)


def read_news(source: str, text: str, latest: str, since: datetime.date) -> list[dict]:
    """Recent announcements from an RSS feed or from the maker's announcements page. ValueError when it holds none."""
    posts = []
    if re.search(r"<rss\b|<item>", text[:5000]):
        for item in ElementTree.fromstring(text).iter("item"):
            day = parsedate_to_datetime(item.findtext("pubDate") or "").date()
            posts.append((day, item.findtext("link") or "", item.findtext("title") or ""))
    else:
        for month, day, year, link, title in POST.findall(text):
            posts.append((datetime.date(int(year), SHORT.index(month) + 1, int(day)), urllib.parse.urljoin(source, link),
                          html.unescape(re.sub(r"<[^>]+>", "", title))))
    if not posts:
        raise ValueError("no announcements found in it")
    return [{"version": latest, "section": str(day), "text": " ".join(title.split()), "link": link.strip(), "source": "news",
             "id": hashlib.sha256(f"news {link.strip()} {title}".encode()).hexdigest()[:12]} for day, link, title in posts if day >= since]


def event(said: str) -> str:
    """A statement without the words that carry no meaning. This names the event: the same sentence with a comma moved
    is the same event, and another sentence about the same page and day is another one."""
    words = (word.rstrip(".,;:") for word in OFF.sub("off", said).split())
    return " ".join(word for n, word in enumerate(words) if word and (word if n else word.lower()) not in SMALL)


def about(name: str) -> tuple[str, set[str]]:
    """What an event is about, and which kinds of ending it states."""
    kinds = {kind for kind, pattern in KIND.items() if re.search(rf"\b{pattern}\b", name, re.I)}
    return " ".join(re.sub(rf"\b(?:{'|'.join(KIND.values())}|and)\b", "", name, flags=re.I).split()), kinds


def read_docs(text: str, notes: str, start: str, latest: str) -> tuple[list[dict], int]:
    """What the documentation says and the release notes do not: days when something changes or ends, and names
    tied to a release in this window. A name documented without a version cannot be dated, so it is not found."""
    found, pages = {}, pages_in(text)
    for title, link, body in pages:
        lead = heading = ""
        for line in body.splitlines():
            plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line).strip(" >|\t").replace("**", "")
            if not plain:
                continue
            if re.match(r"#+ ", plain):
                heading = plain.lstrip("# ")
            item = re.match(r"[*-] ", plain)
            if not item:
                lead = plain if plain.endswith(":") else ""
            statement = f"{lead + ' ' if item and lead else ''}{plain[2:] if item else plain}"
            change = {"version": latest, "section": "", "text": f"{title}: {statement}", "link": link, "source": "docs", "event": event(statement)}
            if day := due(plain):
                change.update(section=day, due=day, under=heading)
                first = found.setdefault((link or title, day, change["event"]), change)
                if first["under"] != heading:  # the same words in another section can end another thing
                    found.setdefault((link or title, day, change["event"], heading), {**change, "text": f"{title}, under {heading}: {statement}"})
                continue
            cited = next((v for v in VERSION.findall(plain) if key(start) < key(v) <= key(latest)), None)
            if cited and any(n not in notes for n in names_in(plain if "`" in plain else f"`{plain}`")):
                found.setdefault(("", cited, change["event"]), {**change, "version": cited})
    for where, change in found.items():
        change["id"] = hashlib.sha256(f"docs {' '.join(where)}".encode()).hexdigest()[:12]
    return list(found.values()), len(pages)


def settled_before(extra: list[dict], known: dict[str, dict]) -> None:
    """Give a reworded event the ID it was settled under, so an edited page does not open it again. Only when the old
    wording is gone, the rest of the sentence is unchanged and no new kind of ending is claimed. Otherwise it is new."""
    current = {c["id"] for c in extra}
    for change in extra:
        if change["id"] in known:
            continue
        subject, kinds = about(change["event"])
        for old in known.values():
            if old.get("source") != "docs" or old["id"] in current or is_open(old) or old.get("link") != change["link"]:
                continue
            if (old.get("due"), "" if old.get("due") else old["version"]) != (change.get("due"), "" if change.get("due") else change["version"]):
                continue
            was, had = about(old.get("event", ""))
            if was == subject and kinds and kinds <= had:
                change["id"] = old["id"]
                current.add(old["id"])
                break


def leads_to_secret(path: str | Path, root: Path) -> bool:
    """True when a link leads to a credential-like file or folder, or into one. The folders it shares with root don't count."""
    if not os.path.islink(path):
        return False
    real, base = Path(os.path.realpath(path)).parts, Path(os.path.realpath(root)).parts
    shared = next((n for n, (a, b) in enumerate(zip(real, base)) if a != b), min(len(real), len(base)))
    return any(SECRET.search(part) for part in real[shared:])


def folders(root: Path, unread: list[str]):
    """Every folder under root once, linked ones too. A link back to a folder already read ends there. A linked folder
    is judged by its own name as well as the link's, so a link cannot bring in one that would be left out."""
    seen = set()
    for folder, dirs, files in os.walk(root, onerror=lambda error: unread.append(str(error.filename)), followlinks=True):
        real = os.path.realpath(folder)
        if real in seen or folder != str(root) and os.path.islink(folder) and Path(real).name in SKIP_DIRS:
            dirs[:] = []
            continue
        seen.add(real)
        yield folder, dirs, files


def called(subject: str) -> str:
    """The tool's command and package name, as one pattern."""
    return "|".join(sorted({re.escape(name) for name in (subject, SUBJECTS.get(subject, (subject,))[0])}, key=len, reverse=True))


def runs(subject: str) -> re.Pattern:
    """A command that starts this tool, by its command or its package name, where a command can stand: at the start of a
    line or a string, after a separator or a runner such as npx, or inside a list or a substitution. Not a folder, a key or
    a word of that name."""
    # The bounds keep one very long line, such as a minified file, from being read again from every place in it.
    word = rf"""(?:(?:[A-Za-z]:)?[^\s"'`=]{{0,300}}[\\/])?(?:{called(subject)})(?:\.exe|\.cmd|\.ps1)?(?:@[\w.-]+)?"""
    # In TOOL=claude other --flag, the program that starts is the other one.
    assigned = rf"""(?<=\w)=(?=["']?{word}["']?\s+[^\s-])"""
    before = (r"(?:(?:^|[|;]|(?<![<>])&(?!>))\s*(?:(?:[-*$>&]|\d+\.)\s+)*|(?!" + assigned + r")[\[({=:`]\s*|\b(?:then|do|else|if|while|until|exec|sudo|env|time|nohup|command"
              r"|timeout(?:\s+-\S+(?:\s+\d\w*(?=\s+\d))?)*\s+\d\S*|xargs(?:\s+-\S+(?:\s+\d+)?)*|(?:npx|bunx|uvx|pnpx)(?:\s+-\S+)*|\w+=\S{0,300})\s+|!\s*)")
    return re.compile(rf"""{before}["']?{word}(?!["']\s*:)(?=["'\s,)\]]|$)""", re.I)


def statement(lines: list[str], at: int) -> tuple[str, int]:
    """The command or list that line `at` belongs to, joined into one line, and where that line starts in it."""
    goes_on = lambda line: re.search(r"(?:[\\`\[(]|(?<![\])}]),)\s*$", line) is not None
    first = last = at
    while first and at - first < 20 and goes_on(lines[first - 1]):
        first -= 1
    while last + 1 < len(lines) and last - at < 20 and goes_on(lines[last]):
        last += 1
    parts = [line.rstrip().removesuffix("\\").removesuffix("`") if n < last else line for n, line in enumerate(lines[first:last + 1], first)]
    return " ".join(parts), sum(len(part) + 1 for part in parts[:at - first])


def quotes(said: str) -> list[int]:
    """For each place in a line, where the innermost quotation around it opened, or -1. An apostrophe inside a word opens none."""
    held, at, n = [], [], 0
    while n < len(said):
        size = 2 if said[n] == "\\" and n + 1 < len(said) else 1
        mark = said[n:n + size]
        if mark in ("'", '"', "\\'", '\\"') and not (mark == "'" and re.match(r"\w'\w", said[max(n - 1, 0):n + 2])):
            opened = next((i for i, (kind, _) in enumerate(held) if kind == mark), None)
            if opened is None:
                held.append((mark, n))
            else:
                del held[opened:]
        at += [held[-1][1] if held else -1] * size
        n += size
    return at


def given(flags: list[int], said: str, tool: re.Pattern) -> set[int]:
    """The places, of these, where a flag is passed to the tool: the tool starts the same command, before the flag, and no
    `--` hands the rest to another program. A separator, a `--` or the end of a sentence inside a quoted argument is text,
    and ends nothing. One pass over the line, however many flags and separators it holds."""
    inside = quotes(said)
    marks = [(name.end(), 0) for name in tool.finditer(said)] + [(at, 2) for at in flags]
    marks += [(m.start(), 1) for m in re.finditer(r"""[|;]|(?<![<>])&(?!>)|(?<!\S)--(?=\s)|(["'])--\1|(?<=\w)[.!?](?=\s+[A-Z])""", said)]
    passed, running = set(), {}  # the quotation each command that still runs was started in, and whether its name is quoted alone
    for at, kind in sorted(marks):
        if kind == 0:
            home = inside[at - 1]
            running[home] = inside[at:at + 1] != [home] and not re.search(r"\s", said[home:at])
        elif kind == 1 and (inside[at] < 0 or said[at] in "\"'"):
            running.clear()
        elif kind == 1:
            running.pop(inside[at], None)
        elif -1 in running or inside[at] in running or any(running.values()):
            passed.add(at)
    return passed


def scan(paths: list[str], wanted: set[str], skip: Path | None = None, subject: str = "") -> tuple[dict[str, list[str]], list[str], dict[str, set[str]], dict[str, int]]:
    """Where each name appears in your files, what could not be read, the files read under each path, and what was left out by kind.
    A line of prose that says the name was replaced is marked so. So is a flag that nothing shows this tool gets: other programs
    use the same flags. A flag of one plain word, such as --json, that nothing shows this tool gets is listed only when
    the same file mentions the tool.
    Files that look like credentials are never opened, through a link either.
    The folder in skip (the tool's own record) is never read, so the record cannot count as your code."""
    hits: dict[str, dict[str, None]] = {}  # places in order, each once
    unread: list[str] = []
    read: dict[str, set[str]] = {}
    left: dict[str, int] = {}
    skip = skip.resolve() if skip else None
    each = [rf"(?<!-){name}(?![\w-])" if name.startswith("--") else re.escape(name) for name in sorted(wanted, key=len, reverse=True)]
    pattern, tool = re.compile(r"(?<![\w])(" + ("|".join(each) or "(?!)") + r")(?!\w|-\d(?!\d{7}))"), runs(subject)
    mention = re.compile(rf"(?<![^\W_])(?:{called(subject)})(?![^\W_])", re.I)
    for start in paths:
        root = Path(os.path.abspath(Path(start).expanduser()))
        if not root.exists():
            sys.exit(f"--against path not found: {root}")
        reached = read.setdefault(str(root), set())
        walk = [(str(root.parent), [], [root.name])] if root.is_file() else folders(root, unread)
        for folder, dirs, files in walk:
            closed = {d for d in dirs if d in SKIP_DIRS or SECRET.search(d) or leads_to_secret(Path(folder, d), root)}
            for d in closed:
                left[f"{d}{os.sep}"] = left.get(f"{d}{os.sep}", 0) + 1
            dirs[:] = [d for d in dirs if d not in closed and Path(folder, d).resolve() != skip]
            for name in files:
                path = Path(folder, name)
                if skip and path.resolve().parent == skip:
                    continue
                secret = SECRET.search(name) or leads_to_secret(path, root)
                if path.suffix not in TEXT or secret or name.startswith(("CHANGELOG", "package-lock")):
                    kind = ("credential-like names" if secret else "changelogs and lock files" if path.suffix in TEXT
                            else path.suffix or "no extension")
                    left[kind] = left.get(kind, 0) + 1
                    continue
                try:
                    if path.stat().st_size > 1_000_000:
                        unread.append(str(path))
                        continue
                    data = path.read_bytes()
                    if b"\0" in data:  # not UTF-8 text: UTF-16 would be searched as if it held no name
                        unread.append(str(path))
                        continue
                    lines = data.decode("utf-8", "replace").splitlines()
                except OSError:
                    unread.append(str(path))
                    continue
                reached.add(str(path))
                named = any(mention.search(line) for line in lines)
                for number, line in enumerate(lines, 1):
                    matches = list(pattern.finditer(line))
                    flags = [m.start() for m in matches if m[1].startswith("--")]
                    if flags:
                        said, offset = statement(lines, number - 1)
                        passed = given([offset + at for at in flags], said, tool)
                    past: dict[str, bool] = {}
                    for match in matches:
                        found = match[1]
                        loose = found.startswith("--") and offset + match.start() not in passed
                        if loose and "-" not in found[2:] and not named:
                            continue
                        if found not in past:
                            name = rf"(?<!\w){re.escape(found)}(?!\w)"
                            past[found] = path.suffix == ".md" and bool(re.search(rf"\b{LEFT}\b[^.,;:?]{{0,40}}?{name}|{name}[^.,;:?]{{0,20}}?\b{GONE}\b", line, re.I))
                        hits.setdefault(found, {})[f"{path}:{number}{PAST if past[found] else LOOSE if loose else ''}"] = None
    return {name: list(places) for name, places in hits.items()}, unread, read, left


def left_out(left: dict[str, int]) -> str:
    """What a search did not open, most frequent first. Folders are named, because a whole part of a project can sit in one."""
    folders = sorted(name for name in left if name.endswith(os.sep))
    kinds = sorted((name for name in left if name not in folders), key=lambda name: (-left[name], name))
    total = sum(left[k] for k in kinds)
    said = [f"{total} file{'s' * (total != 1)} not opened ({', '.join(f'{k} {left[k]}' for k in kinds[:5])}{', ...' if len(kinds) > 5 else ''})"] if kinds else []
    if folders:
        said.append(f"folders skipped: {', '.join(folders[:5])}" + (f" and {len(folders) - 5} more" if len(folders) > 5 else ""))
    return "; ".join(said)


def inside(place: str, folders: list[str]) -> bool:
    """True when a path, with or without a line number, is one of these or lies under one."""
    place = os.path.normcase(place)
    return any(place.startswith((f"{base}:", base.rstrip(os.sep) + os.sep)) for base in map(os.path.normcase, folders))


def widen(record: dict, settled: dict[str, dict], names: dict[str, set[str]], touched: dict[str, list[str]]) -> list[dict]:
    """A decision covers only the folders that were read when it was made. When a settled change names something in a file
    outside them, open it again, whatever project was read before. So too when nothing you had named it then and something
    does now, unless you applied it: then its name is expected. The history keeps the first decision."""
    opened = []
    for ident, change in settled.items():
        if "covers" not in change:
            continue
        places = [p for n in names[ident] for p in touched.get(n, []) if not p.endswith(LOOSE)]
        unread = any(not inside(p, change["covers"]) for p in places)
        if unread or places and not change.get("touches") and change["disposition"] != "applied":
            then = "before these files were read" if unread else "when nothing of yours named it"
            was = {k: change.get(k, "") for k in ("disposition", "reason", "on")} | {"then": then}
            again = copy.deepcopy(change)
            again.update(disposition="test", reason="found in your files since you settled it",
                         on=str(datetime.date.today()), was=[*change.get("was", []), was])
            opened.append(again)
            record["changes"][ident] = again
    return opened


def unassessed(record: dict) -> bool:
    """True when some change in this round was never looked for in your code, and you did not say there is no code to check."""
    return record.get("code") != "none" and any(not c.get("searched") for c in record["changes"].values())


NO_CODE = ("No file of yours was read for these changes, so nothing is known about your code. Run delta again with --against and "
           "the folders that hold it, or with --against none if there is no code to check.")


def builds(paths: list[str]) -> dict[str, str]:
    """What the user ships, with the file that shows it. Other people's changes to these kinds reach them."""
    found: dict[str, str] = {}
    for start in paths:
        root = Path(start).expanduser()
        walk = [(str(root.parent), [], [root.name])] if root.is_file() else folders(root, [])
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
    plain = re.sub(PREFIX, "", text).lower().lstrip("*_ ")
    section = change.get("section", "")
    if BREAKING.search(section) or BREAKS.search(text):
        return 0
    if change.get("due") or text.startswith(UNREAD):
        return 1
    if says_nothing(text):
        return 5
    if GOES.search(text) or not re.match(PREFIX + r"\W*fix", text, re.I) and ENDED.search(text):  # a repair often tells of something that was removed
        return 1
    verbs = (("revert", 1), ("remov", 1), ("deprecat", 1), ("chang", 2), ("add", 3), ("improv", 4), ("fix", 5))
    return next((n for verb, n in verbs if plain.startswith(verb) or n == 1 and verb in section.lower()), 3)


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


def reopen(record: dict, window: list[dict]) -> None:
    """A later release can undo a change you already acted on. Open a copy of that change, once for each undoing.
    The settled one stays in the history as it was, and the copy carries what was decided, when and why."""
    known = {**{c["id"]: c for round_ in record["history"] for c in round_["changes"]}, **record["changes"]}
    for undo in window:
        cited = ADDED_IN.search(undo["text"])
        if not (cited or UNDOES.match(undo["text"])):
            continue
        names = names_in(undo["text"])
        for target in list(known.values()):
            if target["id"] == undo["id"] or target.get("disposition") not in ("applied", "deferred"):
                continue
            if undo["id"] in target.get("undone_by", []) or not names & names_in(target["text"]):
                continue
            if key(target["version"]) != key(cited.group(1)) if cited else key(target["version"]) >= key(undo["version"]):
                continue
            was = {k: target.get(k, "") for k in ("disposition", "reason", "on")}
            again = copy.deepcopy(target)
            again.update(disposition="test", reason=f"{undo['version']} ({undo['id']}) undoes this: {undo['text'][:300]}",
                         on=str(datetime.date.today()), undone_by=[*target.get("undone_by", []), undo["id"]], was=[*target.get("was", []), was])
            known[again["id"]] = record["changes"][again["id"]] = again


def says_nothing(text: str) -> bool:
    return bool(EMPTY_NOTE.fullmatch(text.strip()))


def is_open(change: dict) -> bool:
    return change.get("disposition") in OPEN


def reopened(change: dict) -> bool:
    return is_open(change) and bool(change.get("undone_by"))


def only_named(change: dict) -> bool:
    """True when no hit is a live use for certain: each line says the name was replaced, is a flag that nothing shows this
    tool gets, or is prose using a plain word."""
    return all(place.endswith((PAST, LOOSE)) or (name.isalpha() and name.islower() and re.search(r"\.md:\d+$", place))
               for name, places in change["touches"].items() for place in places)


def show(change: dict, width: int | None) -> None:
    """One change. With no width, all of it: every changed line of a page and every place a name appears.
    Only a changed page is ever cut, and it says so and cannot be settled in bulk: nothing is settled with a part unseen."""
    width = width and max(width, 700)  # the length past which shortened() keeps a page out of a bulk mark
    whole = not width or not change.get("lines") or len(change["text"]) <= width
    text = change["text"] if whole else change["text"][: width - 3] + "..."
    section = change.get("due") or change["section"]
    label = f"[{section}] " if section else ""
    source = change.get("source")
    print(f"  {change['id']}  {source if source in ('news', 'page') or source == 'docs' and change.get('due') else change['version']}  {label}{text}")
    if change.get("link"):
        print(f"           {change['link']}")
    if width and shortened(change, width):
        print(f"           shortened: read all of it with show, ID {change['id']}")
    for verb, lines in change.get("lines", {}).items() if not width else ():
        for line in lines:
            print(f"           {verb}: {line}")
    for name, places in change.get("touches", {}).items():
        # One line that may still use it and one that says it was replaced: together they show which it is.
        past = [place for place in places if place.endswith((PAST, LOOSE))]
        live = [place for place in places if not place.endswith((PAST, LOOSE))]
        places = live[:1] + past[:1] + live[1:] + past[1:]
        more = f" (+{len(places) - 2} more)" if width and len(places) > 2 else ""
        print(f"           {'named: ' if change.get('group') == 'named' else 'touches '}{name}: {', '.join(places[:2] if width else places)}{more}")
    for was in change.get("was", []):
        print(f"           you settled it as {was['disposition']} on {was['on']}{', ' + was['then'] if was.get('then') else ''}: {was['reason']}")
    if change.get("undone_by") or not width and change.get("disposition"):
        print(f"           {change['disposition']}: {change.get('reason', '')}")


def shortened(change: dict, width: int = 700) -> bool:
    """True when a list shows only part of a changed page."""
    return any(len(lines) > 3 for lines in change.get("lines", {}).values()) or bool(change.get("lines")) and len(change["text"]) > width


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
    notes_text = read_changelog(source)
    everything = parse(notes_text)
    released = [c["version"] for c in everything if c["version"] != c.get("unsure")]
    if not released:
        sys.exit(f"No versioned changes found in {source}. Nothing was recorded.")
    latest = max(released, key=key)
    if record["baseline"] and key(latest) < key(record["baseline"]):
        sys.exit(f"{source} ends at {latest}, before {record['baseline']}, which this record already covers. It is out of date or "
                 f"belongs to something else. Nothing was changed.")
    # A heading that may be a later release never moves the baseline, but what stands under it is listed and needs a decision.
    window = [c for c in everything if max(key(c["version"]), key(c.get("unsure", c["version"]))) > key(start)]
    notes = [c for c in window if c["version"] != c.get("unsure") and key(c["version"]) > key(start)]
    unclear = list(dict.fromkeys(c["unsure"] + (f" under {c['version']}" if c["version"] != c["unsure"] else "") for c in window if c.get("unsure")))
    for change in everything:
        if day := due(f"{change['section']} {change['text']}"):
            change["due"] = day
    # A day still ahead matters whichever release announced it.
    window += [c for c in everything if c.get("due") and c not in window]
    manual = args.docs or record.get("docs")
    own = source == SUBJECTS.get(args.subject, (None, None))[1]
    shelf = manual or (DOCS.get(args.subject) if own else None)
    # Each source is read from where that source was last covered, not from the baseline. A source that failed, was turned
    # off or was not known yet is still owed the releases that were closed without it.
    history = record["history"]
    began = min(start, history[0]["from"] if history else start, key=key)
    covered, read = record.setdefault("covered", {}), record.setdefault("read", {})
    owed = []
    compared = "NOT CHECKED: no documentation read"
    documented = "NOT CHECKED: no documentation given. Pass --docs with a file or an https URL"
    texts, moved = {}, []
    sources = [shelf] if isinstance(shelf, str) else shelf or []
    if strange := [one for one in args.accept_docs if one not in sources]:
        sys.exit(f"--accept-docs {strange[0]} is not a documentation source of this run. Name one of: {', '.join(sources) or 'none given'}. Nothing was changed.")
    if shelf == "none":
        documented = "NOT CHECKED: turned off with --docs none"
    elif shelf:
        missed, extra, pages, late = [], {}, 0, []
        for one in sources:
            try:
                page = read_source(one)
            except (OSError, ValueError) as error:
                missed.append(f"could not read {one} ({getattr(error, 'reason', None) or error})")
                continue
            since = min(start, covered.get(one, began), key=key)
            more, count = read_docs(page, "\n".join(c["text"] for c in everything), since, latest)
            for change in more:
                extra.setdefault(change["id"], {**change, "from": one})
            if why := doubt(page):  # what it says is listed, but it is not counted as read
                missed.append(f"{one} {why}, so it may be an error or sign-in page. Pass a Markdown or text version with --docs")
                continue
            if one not in args.accept_docs and (why := unlike(page, [side[one]["pages"] for side in readings(args.subject) if one in side])):
                begins = "".join(c for c in " ".join(page.split())[:60] if c.isprintable())
                missed.append(f'{one} {why}, so it may be an error or sign-in page. It begins "{begins}". Nothing was replaced. '
                              f"If you looked and it is the documentation, run delta again with --accept-docs {one}")
                continue
            if key(since) < key(start):
                late.append(f"{one} from {since}")
            texts[one] = page
            pages += count
            read[one] = latest
        settled_before(list(extra.values()), {**{c["id"]: c for round_ in history for c in round_["changes"]}, **record["changes"]})
        window += extra.values()
        documented = (f"read, {pages} page{'s' * (pages != 1)}: {sum(bool(c.get('due')) for c in extra.values())} with a day still ahead, "
                      f"{sum(not c.get('due') for c in extra.values())} naming something the notes leave out") if texts else ""
        if late:
            documented += f". Read further back than {start}, to cover what an earlier round missed: {', '.join(late)}"
        if texts:
            moved, compared = compare_docs(args.subject, texts, latest)
            window += moved
        if missed:
            gap = f"NOT CHECKED: {', '.join(missed)}"
            documented, compared = "; ".join(filter(None, [documented, gap])), "; ".join([compared, gap] if texts else [gap])
            owed += missed
    if not texts:
        owed = owed or ["documentation"]
    feed = args.news or record.get("news") or (NEWS.get(args.subject) if own else None)
    announced = "NOT CHECKED: no announcements given. Pass --news with an RSS file or an https URL"
    told = {}
    if feed in (None, "none"):
        owed.append("announcements")
    if feed == "none":
        announced = "NOT CHECKED: turned off with --news none"
    elif feed:
        missed, today = [], datetime.date.today()
        recent = oldest = today - datetime.timedelta(days=RECENT)
        for one in [feed] if isinstance(feed, str) else feed:
            # Reach back to the last day this source was read, or to the first round, when that is longer ago.
            last = covered.get(one) or (history[0]["on"] if history else None)
            since = min(recent, datetime.date.fromisoformat(last)) if last else recent
            try:
                told.update({c["id"]: c for c in read_news(one, read_source(one), latest, since)})
                read[one], oldest = str(today), min(oldest, since)
            except (OSError, ValueError, TypeError, ElementTree.ParseError) as error:
                missed.append(f"could not read {one} ({getattr(error, 'reason', None) or error})")
        for change in told.values():
            if day := due(change["text"]):
                change["due"] = day
        window += told.values()
        span = f"in the last {RECENT} days" if oldest == recent else f"since {oldest}"
        announced = "; ".join([f"read, {len(told)} {span}"] * (not missed or bool(told)) + [f"NOT CHECKED: {one}" for one in missed])
        owed += missed
    # Documentation read again replaces what an earlier reading found and nobody settled. A day that has come is kept:
    # it leaves the list of coming days because it happened, not because the page changed.
    current = {c["id"] for c in window}
    today = str(datetime.date.today())
    record["changes"] = {i: c for i, c in record["changes"].items() if i in current or c.get("disposition")
                         or c.get("from") not in texts or c.get("due", today + "~") <= today}
    # Everything still open is part of this run, whatever found it.
    reopen(record, window)
    window += [c for i, c in record["changes"].items() if i not in current and is_open(c)]
    wanted = {c["id"]: sought(c) - {args.subject} for c in window}
    without_code = set(args.against) == {"none"}
    against = [] if without_code else args.against
    # A change settled in an earlier round stays settled; close moved it into history.
    closed = {c["id"]: c for round_ in history for c in round_["changes"]}
    settled = {i: c for i, c in {**closed, **record["changes"]}.items() if not is_open(c)}
    wanted.update({i: sought(c) - {args.subject} for i, c in settled.items() if i not in wanted})
    touched, unread, read_here, left_here = scan(against, set().union(*wanted.values(), set()), state_file(args.subject).parent, args.subject)
    roots = [Path(os.path.abspath(Path(a).expanduser())) for a in against]
    examined = sorted(root for root, files in read_here.items() if files)
    count = len(set().union(*read_here.values(), set()))
    window += [c for c in widen(record, settled, wanted, touched) if c["id"] not in {w["id"] for w in window}]
    for change in window:
        keep = ("disposition", "reason", "on", "undone_by", "was", "covers")
        if change["id"] not in record["changes"] and change["id"] in closed:
            change.update({k: closed[change["id"]][k] for k in keep if k in closed[change["id"]]})
            continue
        kept = record["changes"].get(change["id"], {})
        change.update({k: kept[k] for k in keep if k in kept})
        # Files read in this run speak for themselves, also when they no longer hold the name. Older matches stand only
        # where nothing was read: no --against, or a file that could not be opened this time.
        old = {n: [p for p in places if not roots or p.startswith(tuple(f"{u}{end}" for u in unread for end in (":", os.sep)))]
               for n, places in kept.get("touches", {}).items()}
        found = {n: list(dict.fromkeys([*touched.get(n, []), *old.get(n, [])])) for n in sorted(wanted[change["id"]] | old.keys())}
        change.pop("touches", None)
        if found := {n: places for n, places in found.items() if places}:
            change["touches"] = found
        change["searched"] = kept.get("searched", [])
        record["changes"][change["id"]] = change
    if roots:
        for change in record["changes"].values():
            change["searched"] = examined
        searched = f"{count} file{'s' * (count != 1)} read, searched for shared names under {', '.join(against)}"
        if not examined:
            searched = f"NOT CHECKED: no file this tool reads under {', '.join(against)}. Your project could not be assessed"
        elif empty := [root for root in read_here if root not in examined]:
            searched += f"; NOT CHECKED: no file this tool reads under {', '.join(empty)}"
            owed.append(f"your code under {', '.join(empty)}")
        if left_here:
            searched += f"; NOT CHECKED: {left_out(left_here)}"
        if unread:
            searched += f"; NOT CHECKED: could not read {', '.join(unread[:3])}" + (f" and {len(unread) - 3} more" if len(unread) > 3 else "")
            owed.append(f"{len(unread)} of your files")
        # Folders passed last time and not this time: their matches are dropped, so say that nobody looked there.
        if left := sorted(set(record.get("against", [])) - set(map(str, roots))):
            searched += f"; not searched this time: {', '.join(left)}"
        record.update(against=sorted(map(str, roots)), scanned=today)
    elif without_code:
        searched = "NOT CHECKED: turned off with --against none"
        owed.append("your code")
    else:
        searched = "NOT CHECKED: pass --against" + (f". Matches below are from {record['scanned']}" if record.get("scanned") else "")
        owed.append("your code")
    if args.without is not None:
        record["without"] = [] if args.without == ["none"] else args.without
    away = {} if args.all_surfaces else elsewhere(args.subject, record.get("without", []))
    # Notes that end before the installed version say nothing about it, so the record starts where they end.
    record.update(baseline=record["baseline"] or min(start, latest, key=key), installed=here, latest=latest, owed=owed, code="none" if without_code else "asked")
    if args.changelog:
        record["changelog"] = args.changelog
    if args.docs:
        record["docs"] = args.docs
    if args.news:
        record["news"] = args.news

    ships = builds(against)
    pending = [c for c in window if is_open(c)]
    undone = [c for c in pending if reopened(c)]
    fresh = [c for c in pending if not reopened(c)]
    named = [c for c in fresh if c.get("touches") and only_named(c)]
    yours = [c for c in fresh if c.get("touches") and c not in named]
    dated = sorted((c for c in fresh if c.get("due", "") > today and not c.get("touches")), key=lambda c: c["due"])
    others = [c for c in fresh if not c.get("touches") and c not in dated]
    kinds = {c["id"]: [k for k in ships if KINDS[k].search(c["text"])] for c in others}
    built = [c for c in others if kinds[c["id"]]]
    apart = {c["id"]: surface_of(c["text"], args.subject, away) for c in others if not kinds[c["id"]]}
    rest = [c for c in others if not kinds[c["id"]] and not apart[c["id"]] and not c.get("source")]
    told = [c for c in others if not kinds[c["id"]] and not apart[c["id"]] and c.get("source") == "news"]
    moved = [c for c in others if not kinds[c["id"]] and not apart[c["id"]] and c.get("source") == "page"]
    unsaid = [c for c in others if not kinds[c["id"]] and not apart[c["id"]] and c.get("source") == "docs"]
    far = [c for c in others if apart.get(c["id"])]
    for group, members in (("yours", yours), ("named", named), ("built", built), ("dated", dated), ("news", told), ("docs", unsaid), ("page", moved), ("rest", rest), ("elsewhere", far)):
        for change in members:
            record["changes"][change["id"]]["group"] = group
    path = save(record)
    releases = list(dict.fromkeys(c["version"] for c in notes))
    silent = [v for v in releases if all(says_nothing(c["text"]) for c in notes if c["version"] == v)]
    ahead = " (update available)" if here and key(latest) > key(here) else ""
    print(f"{args.subject}: installed {here or 'unknown'}, latest {latest}{ahead}, looking from {start}")
    if yours or named:
        said = f"{len(yours)} touch your code"
    elif not examined:
        said = "your code was not assessed"
    elif any(touched.get(n) for c in window for n in wanted[c["id"]]):
        said = "no open change touches your code"
    else:
        said = f"0 identifier matches in the {count} file{'s' * (count != 1)} read"
    print(f"{len(window)} changes, {len(window) - len(pending)} already settled, {said}"
          + (f", {len(undone)} open again" if undone else "")
          + (f", {len(named)} named in your files" if named else "")
          + (f", {len(built)} more about what you build ({', '.join(sorted(ships))})" if built else ""))
    if silent:
        print(f"{', '.join(silent)}: the notes do not say what changed. That is not evidence that nothing did.")
    print("\nWHAT THIS RUN CHECKED")
    print(f"  release notes   read, {len(releases)} release{'s' * (len(releases) != 1)}" + (f", {len(silent)} of them silent" if silent else "")
          + (f"; NOT CHECKED: {unsure}" if (unsure := code_lines(notes_text.splitlines())[1]) else "")
          + (f'; NOT CHECKED: what stands above the first release, under "{loose}". Read it in {source}' if (loose := above(notes_text)) else "")
          + (f"; NOT CHECKED: whether {', '.join(unclear)} is a release of its own. Read what is listed for it and give each one a reason" if unclear else ""))
    print(f"  documentation   {documented}")
    print(f"  its wording     {compared}")
    print(f"  announcements   {announced}")
    print(f"  your code       {searched}")
    print("  the software    NOT CHECKED: notes and documentation are what the maker says. Only running old and new shows what it does")
    if undone:
        print("\nOPEN AGAIN: A LATER RELEASE UNDOES SOMETHING YOU SETTLED")
        for change in undone:
            show(change, 400)
    if yours:
        print("\nTOUCHES YOUR CODE")
        for change in sorted(yours, key=rank):
            show(change, 400)
    if named:
        print("\nYOUR FILES NAME IT: READ THE LINE BEFORE YOU CALL IT A DEPENDENCY")
        for change in sorted(named, key=rank):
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
            show(change, 400)
    if told:
        print("\nANNOUNCED BY THE MAKER")
        for change in told:
            show(change, 400)
    if unsaid:
        print("\nIN THE DOCUMENTATION, NOT IN THE RELEASE NOTES")
        for change in sorted(unsaid, key=rank):
            show(change, 400)
    if moved:
        print("\nREWORDED IN THE DOCUMENTATION SINCE YOU LAST CLOSED")
        for change in sorted(moved, key=lambda c: not ENDS.search(c["text"])):
            show(change, 700)
    if rest:
        print("\nEVERYTHING ELSE")
        for change in sorted(rest, key=rank):
            show(change, 400)
    if far:
        print("\nON SURFACES YOU DO NOT RUN (--all-surfaces mixes these back in)")
        for name in dict.fromkeys(apart[c["id"]] for c in far):
            print(f"  {name}: {away[name]}")
        for change in sorted(far, key=rank):
            show(change, 400)
    print(f"\nRecord: {path}")
    return 0


def mark(args) -> int:
    record = load(args.subject)
    if not args.reason.strip():
        sys.exit("A disposition needs a reason. Nothing was marked.")
    if args.ids in ("rest", "elsewhere"):
        # Settling many at once is for what you read and set aside. What your files name and what breaks each get a reason.
        if args.disposition not in BULK:
            sys.exit(f"'{args.ids}' settles many changes at once, so it takes only {', '.join(BULK)}. Nothing was marked.")
        if unassessed(record):
            sys.exit(f"{NO_CODE} Nothing was marked.")
        idents = [i for i, c in record["changes"].items() if c.get("disposition") is None and not c.get("touches")
                  and rank(c) > 1 and not shortened(c) and not c.get("unsure") and (args.ids == "rest" or c.get("group") == "elsewhere")]
    else:
        idents = args.ids.split(",")
        unknown = [i for i in idents if i not in record["changes"]]
        if unknown:
            sys.exit(f"No such change: {', '.join(unknown)}. Nothing was marked.")
    for ident in idents:
        change = record["changes"][ident]
        change.update(disposition=args.disposition, reason=args.reason, on=str(datetime.date.today()),
                      covers=sorted({*change.get("covers", []), *change.get("searched", [])}))
    save(record)
    left = sum(map(is_open, record["changes"].values()))
    print(f"{len(idents)} marked {args.disposition}; {left} open" + (". Run status to see them." if left and args.ids in ("rest", "elsewhere") else ""))
    return 0


def one(args) -> int:
    record = load(args.subject)
    known = {**{c["id"]: c for round_ in record["history"] for c in round_["changes"]}, **record["changes"]}
    unknown = [i for i in args.ids.split(",") if i not in known]
    if unknown:
        sys.exit(f"No such change: {', '.join(unknown)}.")
    for ident in args.ids.split(","):
        show(known[ident], None)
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
    if unassessed(record):
        print(NO_CODE)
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
    if unassessed(record):
        sys.exit(f"{NO_CODE} The baseline stays at {record['baseline']}.")
    record["history"].append({"from": record["baseline"], "to": record["latest"], "on": str(datetime.date.today()),
                              "changes": list(record["changes"].values())})
    # Only what was really read counts as covered. The next run reads the rest from where that source stopped.
    record.setdefault("covered", {}).update(record.pop("read", {}))
    owed = record.pop("owed", [])
    record.update(baseline=record["latest"], changes={})
    if snapshot(args.subject, waiting=True).is_file():
        os.replace(snapshot(args.subject, waiting=True), snapshot(args.subject))
    print(f"{args.subject}: baseline is now {record['baseline']}. Record: {save(record)}")
    if owed:
        print(f"Closed without: {'; '.join(owed)}. The next run that can read them starts from where they stopped.")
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

    class Once(argparse.Action):
        """An option given twice would drop the first value without a word."""
        def __call__(self, parser, args, value, option=None):
            if self.dest in vars(args).setdefault("given", set()):
                parser.error(f"{option} was given twice, and only one can be read. Join the texts in one file, or run once for each.")
            args.given.add(self.dest)
            setattr(args, self.dest, value)

    sub = add("delta", delta)
    sub.add_argument("--since", action=Once, type=lambda s: s if re.fullmatch(VERSION.pattern + r"|\d+\.\d+", s) else sys.exit("--since needs a version such as 1.8.0"))
    sub.add_argument("--installed", action=Once)
    sub.add_argument("--changelog", action=Once, help="a local file or an https URL")
    sub.add_argument("--docs", action=Once, help="documentation to compare with the notes: a file, an https URL, or 'none'; remembered")
    sub.add_argument("--accept-docs", action="append", default=[], metavar="SOURCE",
                     help="count this documentation source as read although it holds little of its last reading, because you looked and it was rewritten")
    sub.add_argument("--news", action=Once, help="the maker's announcements: an RSS file, an https URL of one, or 'none'; remembered")
    sub.add_argument("--against", nargs="*", action="extend", default=[], help="your own code and settings to check, or 'none' when there is no code to check")
    sub.add_argument("--without", action=Once, type=lambda s: s.split(","), metavar="NAMES",
                     help=f"surfaces you do not run, joined with commas, remembered: {', '.join(SURFACES)}; 'none' clears the list")
    sub.add_argument("--all-surfaces", action="store_true", help="list every change together, whatever surface it names")
    sub = add("mark", mark)
    sub.add_argument("ids", help="one ID, several joined with commas, 'rest' for every undecided change that your files "
                     "do not name and that is not breaking, a removal or dated, or 'elsewhere' for those on surfaces you do not run")
    sub.add_argument("disposition", choices=DISPOSITIONS)
    sub.add_argument("reason")
    add("status", status)
    sub = add("show", one)
    sub.add_argument("ids", help="one ID or several joined with commas")
    add("close", close)
    args = top.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
