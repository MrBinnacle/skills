#!/usr/bin/env python3
"""Require every published card to carry the card contract: files, rows, and layout.

AGENTS.md states the contract: a card ships SKILL.md, gotchas.md and
EVIDENCE.md, and its EVIDENCE.md states the recurrence rows. This is the check
behind those sentences. It also enforces size bounds on SKILL.md, verifies that
local links resolve with case matching, and confirms that every reader-facing
auxiliary is reachable from SKILL.md through local links. Output is ASCII-only,
matching the other validators, so a cp1252 console cannot die on a status line.

WHY THE ROW CHECKS LIVE HERE AND NOT IN validate_conformance.py's O4
    An earlier edition of this file said row-level checks belong to O4. They do
    not, and the reason is a boundary SECURITY.md draws itself: O4 is about the
    CONTROLLED fields (`Screen result`, `Paired verdict`) that the front-page
    scoreboard is derived from, under `conformance v6`, whose stated bump rule
    makes "a material change to what counts as meeting one" a version bump --
    and that edition has pre-registered what its first bump carries. The rows
    below are the other contract: ADMISSION.md's criterion 2 (occasions are
    counted, not predicted) and criterion 4 (a card can leave). Admission is
    "getting in", O4 is "staying", and widening `conformance v6` to carry an
    admission row would bump an edition for a change that is not its subject.
    So: the scoreboard's controlled fields stay O4's; the card contract
    AGENTS.md states -- files and recurrence rows -- is this script's.

    The row TABLE is parsed by validate_scoreboard.evidence_fields, imported
    rather than restated. That function skips fenced blocks and takes the first
    occurrence of a row on purpose; a second parser here would be a second set
    of those rules, and the two would disagree on exactly the records that
    document their own format.

DISCOVERY: BY DIRECTORY, NOT BY THE SKILL.md MARKER
    Deliberately wider than validate_conformance.py's `skills/*/*/SKILL.md`
    glob. A checker that finds cards *by* SKILL.md can never report the card
    whose missing file is SKILL.md: the one card it must refuse is the one it
    cannot see.

    What the wider walk costs is that every directory two levels under
    `skills/` gets claimed as a published card, so the two things the tree
    already says are not published are honoured here rather than re-decided --
    the unshipped buckets AGENTS.md sanctions for parking work in progress,
    and dot-directories. The vocabulary is validate_scoreboard.py's own
    frozenset, imported rather than restated, so widening it stays a one-place
    edit; that is the same delegation validate_conformance.py makes for the
    controlled-field names, and it keeps this script's `N published card(s)`
    and the front page's `N admitted` from being two different numbers.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Final

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import validate_scoreboard as scoreboard  # noqa: E402

REQUIRED_FILES: Final[tuple[str, ...]] = ("SKILL.md", "gotchas.md", "EVIDENCE.md")

# The two rows a published card's EVIDENCE.md owes. `Occasions counted` answers
# ADMISSION.md's criterion 2 in the card's own file; `Re-screen trigger` is what
# criterion 4 needs to let the card leave. Both were already convention; this is
# the check that makes them contract.
OCCASIONS_ROW: Final[str] = "Occasions counted"
RESCREEN_ROW: Final[str] = "Re-screen trigger"
# Values that fill the row without naming an event (#600). Matched against the
# whole value after stripping asterisks, backticks, spaces and periods, then
# lower-casing, so a real trigger that opens with the word None passes. The
# period is stripped here and not in the empty-row check, so None. and a row
# of dots (stripped to the empty string) land here. The en and em dashes are
# built with chr() so the source and every printed report stay ASCII.
RESCREEN_PLACEHOLDERS: Final[frozenset[str]] = frozenset(
    {"", "none", "n/a", "tbd", "-", chr(0x2013), chr(0x2014)}
)

# The measured-demand row (#106). A dispatch is one invocation of a card --
# demand evidence, never recurrence, lift or worth (docs/adr/0001: a dispatch
# count is fan-out, and writing it into the recurrence row is the inflation
# ADMISSION.md criterion 2 refuses). The row is required so it cannot be
# silently dropped, and its form is checked: it opens with an integer or the
# exact phrase "No recorded dispatch" (the two trap cards fire through hook
# mechanisms the platform counter cannot see, so their zero must read as "no
# recorded dispatch", never "unused"), and it carries its measurement date,
# because a measured figure without a date cannot be judged stale.
DISPATCH_ROW: Final[str] = "Dispatches recorded"
# [1-9]: a zero written as a numeral is refused -- the invariant is that a
# zero reads "No recorded dispatch", so the counter's blindness to hook and
# always-loaded firings cannot be read as "unused".
DISPATCH_OPEN_RE: Final[re.Pattern[str]] = re.compile(
    r"^\s*(?:[1-9]\d*\b|No recorded dispatch\b)"
)
# The date check anchors on the "measured <date>" clause, not on any date in
# the row: every live row also carries the delta-log inception date in its
# boilerplate, so a bare DATE_RE search would stay satisfied after the actual
# measurement clause was dropped.
DISPATCH_MEASURED_RE: Final[re.Pattern[str]] = re.compile(
    r"\bmeasured 20\d{2}-\d{2}-\d{2}\b"
)

# #354: the evidence-scope row. Presence is this script's contract; the VALUE
# is conformance O5's, derived from the card's linked receipt under
# --harness-root. Quarantine cards and scripts/fixtures/ are not published
# cards here (find_cards walks skills/<bucket>/<card> only), so they owe
# nothing -- the same boundary every other contract row already sits behind.
EVIDENCE_SCOPE_ROW: Final[str] = "Evidence scope"

# ADR 0010: a card that rests on no counted failure states what it contributes
# instead, with the date of the run where that was seen. Owed only at zero
# occasions; at one or more, the occasions row already carries the case.
CONTRIBUTION_ROW: Final[str] = "Contribution"

# #355: the applicability-scope row, written by the card's author in the form
# `For: <situations>. Not established for: <situations>.` Only the FORM is
# checked: both labels, case-sensitive, each followed by something. Whether the
# situations are honest, and whether the description claims more than them, is
# review (AGENTS.md promotion step 2); no check here reads their wording.
APPLICABILITY_ROW: Final[str] = "Applicability scope"
APPLICABILITY_FOR: Final[str] = "For:"
APPLICABILITY_NOT: Final[str] = "Not established for:"

REQUIRED_EVIDENCE_ROWS: Final[tuple[str, ...]] = (
    OCCASIONS_ROW,
    DISPATCH_ROW,
    RESCREEN_ROW,
    EVIDENCE_SCOPE_ROW,
    APPLICABILITY_ROW,
)

# ADMISSION.md criterion 2: the failure recurs independently, "it is not a
# one-off". One counted occasion is a one-off, so the card says so in its own
# file rather than leaving a reader to do the arithmetic. The label is required
# BELOW the threshold and refused at or above it: a stale honesty label is its
# own kind of dishonest, and a card that has left the tier should
# not keep wearing the warning.
INDEPENDENT_OCCASIONS: Final[int] = 2
THIN_LABEL: Final[str] = "RECURRENCE-THIN"

# ADR 0008: a card loads in every session only when it clears the always-on
# bar, INDEPENDENT_OCCASIONS counted occasions or a controlled result
# (validate_scoreboard.carries_controlled_result). Below it the card ships by
# hand. The rule reads one way only: a card that clears the bar may still be
# by hand under the AGENTS.md topology rule, as im-down is.
ALWAYS_ON_ADR: Final[str] = (
    "docs/adr/0008-always-on-needs-two-occasions-or-a-controlled-result.md"
)
BY_HAND_RE: Final[re.Pattern[str]] = re.compile(
    r"^disable-model-invocation:\s*true\s*$", re.MULTILINE
)

# The count opens the row, because the first thing the row says is the number.
COUNT_RE: Final[re.Pattern[str]] = re.compile(r"^\s*(\d+)\b")
DATE_RE: Final[re.Pattern[str]] = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b")

# The reverse direction's scope rule (#105, settled by measurement 2026-08-24).
# Every row check below takes the row as subject and the card as reference;
# nothing asked whether the card records an occurrence the row failed to cite,
# so an undercount stayed green. The scope of the reverse check is a rule about
# HOW an occurrence is recorded, not a list of dates to ignore: a line carrying
# both a date and the collection's own term of art -- "occurrence" -- is an
# occurrence record, and every such date must be cited in the row.
#
# Why not every date in the card: measured against the nine published cards,
# a full-haystack demand flags all nine, on dates that are demonstrably not
# occurrences -- screen dates, methodology pins, verification dates, and
# validation-genre OBSERVED entries (the gate card's own record distinguishes
# "the gate correctly rejected a candidate" from the failure it addresses
# occurring). Measured the same day: zero occurrence-marked uncited lines
# across the nine cards, so this rule passes the live tree and bites on the
# recording convention going forward -- freshness enforcement without
# red-flagging a healthy card. AGENTS.md step 1 stays the human half: record
# the occurrence where it happened; this is the check that the row then
# counts it.
#
# The plural matches too -- cross-review reproduced a record worded "two
# further occurrences" evading a singular-only pattern, and the plural is the
# natural phrasing when several land in one line. The lookbehind refuses
# hyphenated compounds: "co-occurrences" is a correlational-texture term one
# live card uses in a row that explicitly disclaims being occurrence
# evidence, and matching inside it would red-flag that healthy card.
OCCURRENCE_MARK: Final[re.Pattern[str]] = re.compile(
    r"(?<![\w-])occurrences?\b", re.IGNORECASE
)

# AGENTS.md: "SKILL.md within 400 to 7,168 bytes."  The 5,120 target is a
# review trigger, not a gate — do not fail on it.
SKILL_SIZE_MIN: Final[int] = 400
SKILL_SIZE_MAX: Final[int] = 7168

# Patterns for files that are test/build support, not reader-facing.  Each
# pattern must match at least one real file across the published tree once
# the tree uses any exemption; a stale pattern matching nothing is caught
# by stale_exemption_breaches.  Patterns are fnmatch-style on the basename.
_EXEMPTION_PATTERNS: Final[tuple[str, ...]] = (
    "test_*.py",
    "fixture-*.md",
    "CONFIG.example.json",
)

# Directories that are test/build infrastructure, not reader-facing.
# Reviewed exemption list: each must match something once any exemption is in use.
_EXEMPTION_DIRS: Final[frozenset[str]] = frozenset({"evals"})

# Never reader-facing; never stale-checked. Generated bytecode, VCS, editor junk.
_SKIP_DIRS: Final[frozenset[str]] = frozenset({"__pycache__", ".git"})


# Pre-existing breaches this gate inherits, recorded on the day it landed.
#
# The gate's first run is a MEASUREMENT, not a migration: repairing these cards is
# separate work and belongs with whoever migrates them. Landing the gate red would
# force that migration through the back door, which is what this list prevents.
#
# The list can only SHRINK. An entry whose breach no longer occurs is reported as
# stale and FAILS the gate, so a card that gets fixed forces the entry out rather
# than quietly keeping its exemption. Nothing here can rot unnoticed.
#
# An entry is (card path relative to the repo root, rule kind, exact breach text).
# The text is part of the key, so a card on this list that gains a second breach of
# the same kind is refused rather than waived with the first. Rule kinds are the
# names in _RULES below; a typo is caught because the entry can never match and is
# reported stale on the next run.
_ALLOWLIST_RECORDED: Final[str] = "2026-09-06"
_UNREACHABLE: Final[str] = "not reachable from SKILL.md through local links: "
_ALLOWLIST: Final[frozenset[tuple[str, str, str]]] = frozenset({
    # No card is over the 7,168-byte ceiling any more: decision-rights (#385)
    # and subagent-handback (#384) left this list on 2026-10-17.
    # EVIDENCE.md and gotchas.md are not reachable from these cards' SKILL.md.
    # Twelve of fourteen cards, measured 2026-09-06. pull-rebase left on
    # 2026-10-19 (#467 slice A): its SKILL.md now links EVIDENCE.md.
    ("skills/engineering/clirunner-env", "reachability", _UNREACHABLE + "EVIDENCE.md"),
    ("skills/engineering/stale-deploy", "reachability", _UNREACHABLE + "EVIDENCE.md"),
    ("skills/engineering/halt-as-deliverable", "reachability", _UNREACHABLE + "EVIDENCE.md"),
    ("skills/engineering/im-down", "reachability",
     _UNREACHABLE + "EVIDENCE.md, close_session.py, snapshot_state.py, validate_packet.py"),
    ("skills/engineering/im-up", "reachability",
     _UNREACHABLE + "EVIDENCE.md, open_session.py, validate_packet.py"),
    ("skills/engineering/mocked-stub", "reachability", _UNREACHABLE + "EVIDENCE.md"),
    ("skills/engineering/pretooluse-prose", "reachability", _UNREACHABLE + "EVIDENCE.md"),
    ("skills/engineering/vacuous-check", "reachability", _UNREACHABLE + "EVIDENCE.md"),
    ("skills/meta/dead-predicate", "reachability", _UNREACHABLE + "EVIDENCE.md"),
    ("skills/orchestration/decision-rights", "reachability", _UNREACHABLE + "EVIDENCE.md"),
})


def find_cards(root: Path) -> list[Path]:
    """Every published card directory: skills/<bucket>/<card>.

    A dot-named directory at card depth is not a card. Each bucket is its own
    plugin root and carries `.claude-plugin/plugin.json` beside its cards
    (#314); reading that as a card demanded EVIDENCE.md of a manifest folder.
    An `evals` directory at card depth is a plugin-level eval suite, not a
    card (#315).
    """
    skills = root / "skills"
    if not skills.is_dir():
        return []
    return sorted(
        card
        for bucket in skills.iterdir()
        if bucket.is_dir()
        and not bucket.name.startswith(".")
        and bucket.name not in scoreboard.UNSHIPPED_BUCKETS
        for card in bucket.iterdir()
        if card.is_dir()
        and not card.name.startswith(".")
        and card.name != "evals"
    )


def missing_files(card: Path) -> list[str]:
    return [name for name in REQUIRED_FILES if not (card / name).is_file()]


def corroborating_text(card: Path, *rows: str) -> str:
    """Everything the card records EXCEPT the given rows themselves.

    A count is only as good as what it points at. Checking the row's dates
    against the row's own text would pass any number a card cares to write
    beside any dates it cares to invent, which is the self-certifying shape
    this collection exists to refuse. So the row is cut out of the haystack
    first, and every date it states has to appear in what is left.

    WHERE THAT STOPS SHORT, stated because the gap is load-bearing: the
    haystack is every `*.md` in the card, EVIDENCE.md included, so a SIBLING
    ROW of the same record corroborates the count. Two published cards rest on
    exactly that -- disposition-schema's 2026-07-10 and
    subagent-handback's 2026-07-12 are recorded in `Validated
    against` and `Observed in use`, not in gotchas.md or a case study -- and
    they are the two cards whose count carries them past the thin threshold.
    Narrowing the haystack to the card's OTHER files turns both red, so it is
    a recount rather than a refactor: AGENTS.md step 1 says record the
    occurrence where it happened, and moving those records is a call for
    whoever holds them.

    The dispatch row is excised alongside the occasions row (cross-review
    finding, 2026-08-24): every published card's dispatch row carries its
    measurement date and the delta-log inception date, so leaving it in the
    haystack auto-corroborates those two dates for any count a maintainer
    cares to write -- a sibling row is corroboration only when it records
    something, and the dispatch row's dates are boilerplate, not records.
    """
    parts = []
    for path in sorted(card.rglob("*.md")):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for row in rows:
            if row:
                text = text.replace(row, "")
        parts.append(text)
    return "\n".join(parts)


# The published description bar. AGENTS.md step 2a has required <= 200
# characters since the collection began, and that step was the only thing
# enforcing it -- "the edit IS the enforcement". On 2026-08-24 six candidates
# were promoted and THREE shipped over the bar, at 210, 226 and 235, because
# the promotion pass did not run the authoring skill whose job that is.
#
# A discipline that must fire cannot live only in a step a human or a model has
# to remember. That is this collection's own layer-placement rule, applied to
# the collection. This check is what makes the bar deterministic.
#
# Why 200 rather than the specification's 1024: an installed card's description
# is loaded at startup whether or not the card ever fires, so its length is
# paid for by every session in every project that installs it. The
# specification bounds what a reader can parse. This bounds what a user pays.
DESCRIPTION_LIMIT: Final[int] = 200

FRONTMATTER_RE: Final[re.Pattern[str]] = re.compile(r"\A---\r?\n(.*?)\r?\n---", re.S)
DESCRIPTION_LINE_RE: Final[re.Pattern[str]] = re.compile(
    r"^description:\s*(\S.*?)\s*$", re.MULTILINE
)
QUOTED_VALUE_RE: Final[re.Pattern[str]] = re.compile(
    r"""("(?:[^"\\]|\\.)*"|'(?:[^']|'')*')(?:\s+#.*)?"""
)
# What YAML 1.1 or 1.2 reads as a null, boolean, number or date when it is
# written unquoted. `3d-printing` and `1st` are strings to both (#648).
NOT_TEXT_RE: Final[re.Pattern[str]] = re.compile(
    r"~|null|true|false|yes|no|on|off|[-+]?\.(?:inf|nan)"
    r"|[-+]?(?:0b[01_]+|0o[0-7]+|0x[\da-f_]+|\d[\d_]*(?::[0-5]?\d)+(?:\.[\d_]*)?"
    r"|(?:\d[\d_]*(?:\.[\d_]*)?|\.\d[\d_]*)(?:e[-+]?\d+)?)"
    r"|\d{4}-\d\d?-\d\d?(?:(?:t|\s+)[\d:.]+(?:\s*(?:z|[-+][\d:]+))?)?",
    re.IGNORECASE,
)
# An escape such as `\0` stands for one character this bar cannot read as text.
ESCAPE_RE: Final[re.Pattern[str]] = re.compile(r"\\(?:x[\da-fA-F]{2}|u[\da-fA-F]{4}|U[\da-fA-F]{8}|.)")


def description_spans_lines(card: Path) -> bool:
    """True when the description key's value may reach past its own line.

    The length bar reads one line, so any YAML form that continues the value
    elsewhere would escape it. Read before quotes are stripped: `">= two"` is a
    one-line string, and `>=` unquoted is not. A blank line or a comment line does
    not end a value, so the line that decides is the next one holding content.
    """
    block = FRONTMATTER_RE.match((card / "SKILL.md").read_text(encoding="utf-8-sig", errors="replace"))
    if block is None:
        return False
    lines = block.group(1).splitlines()
    for number, line in enumerate(lines):
        if line.startswith("description:"):
            raw = line[len("description:"):].strip()
            following = next((text for text in lines[number + 1:] if text.strip() and text.lstrip()[0] != "#"), "")
            is_open_quote = raw[:1] in ('"', "'") and QUOTED_VALUE_RE.fullmatch(raw) is None
            return not raw or raw[0] in ">|!&*#[{" or is_open_quote or following[:1] in (" ", "\t")
    return False


def stated_description(card: Path) -> str | None:
    """The card's description as written, or None if it states none.

    Surrounding quotes are stripped before measuring, so a quoted and an
    unquoted spelling of the same sentence measure the same. Quoting is a YAML
    requirement -- two published cards needed it for a colon on 2026-08-24 --
    and it must not cost a card two characters of its budget. A trailing comment
    is not part of the value, and an unquoted `~` or `123` is not text.
    """
    skill_md = card / "SKILL.md"
    if not skill_md.is_file():
        return None
    block = FRONTMATTER_RE.match(skill_md.read_text(encoding="utf-8-sig", errors="replace"))
    if block is None:
        return None
    found = DESCRIPTION_LINE_RE.search(block.group(1))
    if found is None:
        return None
    quoted = QUOTED_VALUE_RE.fullmatch(found.group(1))
    if quoted is not None:
        return quoted.group(1)[1:-1]
    value = re.sub(r"\s+#.*$", "", found.group(1))
    return None if NOT_TEXT_RE.fullmatch(value) else value


def description_breaches(card: Path) -> list[str]:
    """Breaches of the published description bar, in report order."""
    if not (card / "SKILL.md").is_file():
        # Already reported as a missing required file. Saying it twice in
        # different words would inflate the breach count over one defect.
        return []
    block = FRONTMATTER_RE.match((card / "SKILL.md").read_text(encoding="utf-8-sig", errors="replace"))
    # shortcut: a lone `description:` line inside another key's open quote still reads
    # as the key, which skills-ref refuses as a missing description; track open quotes
    # here if the spec gate stops running on every published card.
    keys = sum(line.startswith("description:") for line in block.group(1).splitlines()) if block else 0
    if keys > 1:
        return [
            f"SKILL.md frontmatter has {keys} lines, not one, that start with `description:`. "
            "Any but the key is a duplicate key or a line inside another key's value, "
            "so this bar cannot tell which one to measure. Keep only the key"
        ]
    if description_spans_lines(card):
        return [
            "SKILL.md description is not a one-line value (it is empty on its key's "
            "line, opens with a YAML indicator, leaves a quote open, or continues on "
            "an indented line), so this bar cannot measure its length. Write it on "
            "one line"
        ]
    description = stated_description(card)
    if not description:
        return [
            "SKILL.md states no frontmatter description. It is the only thing "
            "that decides whether a model-invocable card is ever reached"
        ]
    if not ESCAPE_RE.sub("", description).strip():
        return [
            "SKILL.md description holds no readable text: once its escapes and spaces "
            "are set aside, nothing is left. Write the words a model reads to decide"
        ]
    if len(description) > DESCRIPTION_LIMIT:
        return [
            f"SKILL.md description is {len(description)} characters, over the "
            f"published bar of {DESCRIPTION_LIMIT}. It is loaded at startup in "
            "every session that installs this card, whether or not it fires"
        ]
    return []


def applicability_breach(value: str) -> str | None:
    """The first way an Applicability scope value breaks the two-part form."""
    text = value.strip()
    form = f"'{APPLICABILITY_FOR} <situations>. {APPLICABILITY_NOT} <situations>.'"
    if not text.startswith(APPLICABILITY_FOR):
        return f"{APPLICABILITY_ROW} does not open with '{APPLICABILITY_FOR}'; the form is {form}"
    head, found, tail = text[len(APPLICABILITY_FOR):].partition(APPLICABILITY_NOT)
    if not found:
        return f"{APPLICABILITY_ROW} has no '{APPLICABILITY_NOT}' part; the form is {form}"
    if not head.strip(" ."):
        return f"{APPLICABILITY_ROW} '{APPLICABILITY_FOR}' part is empty; the form is {form}"
    if not tail.strip(" ."):
        return f"{APPLICABILITY_ROW} '{APPLICABILITY_NOT}' part is empty; the form is {form}"
    return None


def evidence_breaches(card: Path) -> list[str]:
    """Contract breaches in one card's EVIDENCE.md rows, in report order."""
    evidence = card / "EVIDENCE.md"
    if not evidence.is_file():
        # Already reported as a missing required file. Saying it twice in
        # different words would inflate the breach count over one defect.
        return []
    rows = scoreboard.evidence_fields(evidence, REQUIRED_EVIDENCE_ROWS)
    breaches = [
        f"EVIDENCE.md states no {name} row (an empty row is the same refusal: "
        "the card has not said)"
        for name in REQUIRED_EVIDENCE_ROWS
        if not rows.get(name, "").strip("* `")
    ]
    raw_rescreen = rows.get(RESCREEN_ROW, "")
    rescreen = raw_rescreen.strip("* `.").lower()
    # An empty row is already refused above; only a filled row is checked here.
    if raw_rescreen.strip("* `") and rescreen in RESCREEN_PLACEHOLDERS:
        breaches.append(
            f"EVIDENCE.md {RESCREEN_ROW} row holds the placeholder "
            f"{ascii(rescreen)}, which names no event. The card has not said what "
            "would let it leave"
        )
    applicability = rows.get(APPLICABILITY_ROW, "")
    if applicability.strip("* `"):
        malformed = applicability_breach(applicability)
        if malformed:
            breaches.append(malformed)
    dispatch = rows.get(DISPATCH_ROW, "")
    if dispatch.strip("* `"):
        if not DISPATCH_OPEN_RE.match(dispatch):
            breaches.append(
                f"{DISPATCH_ROW} must open with a nonzero integer count or "
                f"the exact phrase 'No recorded dispatch': {dispatch[:60]!r}"
            )
        elif not DISPATCH_MEASURED_RE.search(dispatch):
            breaches.append(
                f"{DISPATCH_ROW} states no 'measured <date>' clause. A "
                "measured figure without its measurement date cannot be "
                "re-derived or judged stale"
            )

    occasions = rows.get(OCCASIONS_ROW, "")
    counted = COUNT_RE.match(occasions)
    if not counted:
        if occasions.strip("* `"):
            breaches.append(
                f"{OCCASIONS_ROW} does not open with an integer: {occasions[:60]!r}. "
                "A count that is not a number cannot be checked against anything"
            )
        return breaches

    count = int(counted.group(1))
    dates = DATE_RE.findall(occasions)
    # Not de-duplicated, and that is a choice with a cost: two occasions can
    # honestly fall on one date, so collapsing repeats would refuse a true
    # count -- but it also means a repeated date satisfies the arithmetic,
    # which is the fan-out inflation ADMISSION.md criterion 2 names. The
    # arithmetic cannot tell the two apart; only a reader can.
    if count != len(dates):
        breaches.append(
            f"{OCCASIONS_ROW} states {count} but cites {len(dates)} dated "
            f"reference(s): {', '.join(dates) or 'none'}"
        )
    haystack = corroborating_text(card, occasions, dispatch)
    uncorroborated = [d for d in dates if d not in haystack]
    if uncorroborated:
        breaches.append(
            f"{OCCASIONS_ROW} cites {', '.join(uncorroborated)}, which no other "
            "file in the card records. Record the occurrence where it happened, "
            "then count it"
        )

    # The reverse direction: the card checked against the row. Scope rule and
    # its measurement are at OCCURRENCE_MARK's definition.
    uncited: list[str] = []
    cited = set(dates)
    for line in haystack.splitlines():
        if OCCURRENCE_MARK.search(line):
            uncited.extend(
                d for d in DATE_RE.findall(line)
                if d not in cited and d not in uncited
            )
    if uncited:
        breaches.append(
            f"the card records dated occurrence(s) {', '.join(uncited)} that "
            f"{OCCASIONS_ROW} does not cite. Count the occurrence, or reword "
            "the record if it is not one"
        )

    labelled = THIN_LABEL in evidence.read_text(encoding="utf-8", errors="replace")
    if count == 0:
        contribution = scoreboard.evidence_fields(evidence, (CONTRIBUTION_ROW,)).get(
            CONTRIBUTION_ROW, ""
        )
        if not contribution.strip("* `"):
            breaches.append(
                f"0 counted occasions and no {CONTRIBUTION_ROW} row. A card that "
                "rests on no failure states what a person can accomplish with it "
                "(ADMISSION.md criterion 1)"
            )
        elif not DATE_RE.search(contribution):
            breaches.append(
                f"{CONTRIBUTION_ROW} cites no dated run. Say when and where the "
                "contribution was seen"
            )
    elif count < INDEPENDENT_OCCASIONS and not labelled:
        breaches.append(
            f"{count} counted occasion(s) is under {INDEPENDENT_OCCASIONS}, so "
            f"EVIDENCE.md must carry the {THIN_LABEL} label. ADMISSION.md "
            "criterion 2 asks for occasions that are counted, and one is a one-off"
        )
    if labelled and count != 1:
        breaches.append(
            f"{count} counted occasions, so the {THIN_LABEL} label is stale and "
            "must come off"
            if count
            else f"0 counted occasions, so the {THIN_LABEL} label has no recurrence "
            "to describe. Drop it"
        )
    return breaches


def is_by_hand(card: Path) -> bool:
    """True when the card's frontmatter sets `disable-model-invocation: true`."""
    block = FRONTMATTER_RE.match(
        (card / "SKILL.md").read_text(encoding="utf-8-sig", errors="replace")
    )
    return block is not None and BY_HAND_RE.search(block.group(1)) is not None


def always_on_bar_breaches(card: Path) -> list[str]:
    """A model-invocable card must clear the always-on bar (ADR 0008)."""
    evidence = card / "EVIDENCE.md"
    if not (card / "SKILL.md").is_file() or not evidence.is_file():
        # Already reported as a missing required file.
        return []
    if is_by_hand(card):
        return []
    occasions = scoreboard.evidence_fields(evidence, (OCCASIONS_ROW,)).get(OCCASIONS_ROW, "")
    counted = COUNT_RE.match(occasions)
    if counted is None:
        # evidence_breaches already refuses a row that opens with no integer.
        return []
    count = int(counted.group(1))
    if count >= INDEPENDENT_OCCASIONS or scoreboard.carries_controlled_result(evidence):
        return []
    return [
        f"model-invocable with {count} counted occasion(s) and no controlled "
        f"result, so it is below the always-on bar ({ALWAYS_ON_ADR}). Set "
        "`disable-model-invocation: true` in SKILL.md until the card counts "
        f"{INDEPENDENT_OCCASIONS} occasions or a Screen result or Paired verdict "
        "records a result other than UNMEASURED"
    ]


ORIGIN_ROW: Final[str] = "Origin"

# Locators in an OBSERVED Origin row. A reviewer follows a locator to evidence
# the card's provenance claim rests on. The check verifies that in-repository
# locators resolve -- it does not read the target and judge whether it supports
# the claim. That stays a review question.
#
# Patterns for extracting locators from the Origin row value:
# 1. Markdown link targets: [text](target) -- local paths and external URLs
# 2. Bare external URLs (http/https/mailto)
# 3. File paths after labels: Details: <path>, Full entry: <path>, etc.
#    The path is delimited by whitespace, an arrow (→), or end of text.
# 4. Commit SHAs: 40-character hex strings
_LOCATOR_LINK_RE: Final[re.Pattern[str]] = re.compile(
    r"\[([^\]]+)\]\(([^)]+)\)"
)
# Bare external references. Trailing sentence punctuation is stripped after match.
_LOCATOR_URL_RE: Final[re.Pattern[str]] = re.compile(
    r"https?://[^\s\]|>]+|mailto:[^\s\]|>]+"
)
# Match file paths after known labels. The path ends at whitespace, a right
# arrow (used as a section separator in Origin rows), or punctuation. The
# optional extension group prefers a filename shape over bare prose after a
# label. Stripped trailing punctuation before use.
_LOCATOR_PATH_RE: Final[re.Pattern[str]] = re.compile(
    r"(?:Details|Full entr(?:y|ies)|Full traces?)\s*:\s*\[?([^\s\].,;:)\]→]+(?:\.[a-zA-Z0-9]+)?)"
)
_LOCATOR_SHA_RE: Final[re.Pattern[str]] = re.compile(
    r"\b([0-9a-f]{40})\b"
)


def _is_external_locator(loc: str) -> bool:
    return loc.startswith(("http://", "https://", "mailto:"))


def _extract_locators(origin_value: str) -> list[str]:
    """Extract locators from an OBSERVED Origin row value.

    A locator is something a reviewer can follow to evidence: a markdown link
    target (local or external), a bare external URL, a file path after a known
    label, or a commit SHA. Bare prose (e.g. 'a personal production project')
    carries no resolvable identity and is not a locator.
    """
    locators: list[str] = []

    # Markdown link targets, including external URLs.
    for m in _LOCATOR_LINK_RE.finditer(origin_value):
        locators.append(m.group(2))

    # Bare external URLs not already captured as link targets.
    for m in _LOCATOR_URL_RE.finditer(origin_value):
        locators.append(m.group(0).rstrip(".,;:)"))

    # File paths after known labels (in-repo forms only; URLs handled above).
    for m in _LOCATOR_PATH_RE.finditer(origin_value):
        path = m.group(1).rstrip(".")
        if not _is_external_locator(path):
            locators.append(path)

    # Commit SHAs.
    for m in _LOCATOR_SHA_RE.finditer(origin_value):
        locators.append(m.group(1))

    return locators


def origin_locator_breaches(card: Path) -> list[str]:
    """An OBSERVED Origin asserts an occurrence and requires a locator.

    A resolvable locator is one a reviewer can follow to something that
    exists: a path in this repository, a commit SHA in this repository,
    a dated entry in dispositions/, a named record in a sibling repository,
    or an external reference carrying enough identity to be looked up.

    This check establishes that an OBSERVED claim has attached evidence
    that can be located and inspected. It does not establish that the
    underlying event occurred -- that stays a review question.
    """
    evidence = card / "EVIDENCE.md"
    if not evidence.is_file():
        return []

    rows = scoreboard.evidence_fields(evidence, (ORIGIN_ROW,))
    origin = rows.get(ORIGIN_ROW, "")
    opening = origin.lstrip("* `_").upper()

    if not opening.startswith("OBSERVED"):
        return []

    locators = _extract_locators(origin)
    if not locators:
        return [
            "Origin states OBSERVED but no locator identifies evidence a "
            "reviewer can inspect. An OBSERVED claim asserts an occurrence; "
            "asserting one requires attaching a locator"
        ]

    breaches: list[str] = []
    seen: set[str] = set()
    for loc in locators:
        if loc in seen:
            continue
        seen.add(loc)

        # Commit SHA: check it exists in this repository.
        if re.fullmatch(r"[0-9a-f]{40}", loc):
            try:
                result = subprocess.run(
                    ["git", "cat-file", "-t", loc],
                    capture_output=True,
                    text=True,
                    cwd=str(card),
                    timeout=10,
                )
                if result.returncode != 0:
                    breaches.append(
                        f"Origin locator names commit SHA {loc[:12]}... which "
                        "is not present in this repository"
                    )
            except (subprocess.TimeoutExpired, OSError) as error:
                # A check that cannot run has not passed: a fabricated SHA
                # would otherwise clear this gate wherever git is missing.
                breaches.append(
                    f"Origin locator names commit SHA {loc[:12]}... which could "
                    f"not be checked: {error}"
                )
            continue

        # External reference: accepted as a locator (reviewer can follow it).
        # Reachability is not checked -- that would turn this gate into a
        # network oracle and fail closed on every offline run.
        if _is_external_locator(loc):
            continue

        # In-repository path: must resolve relative to the card directory.
        candidate = card / loc
        if not candidate.exists():
            # Try from the repo root as well, for absolute-style paths.
            repo_root = card
            while repo_root.name != "skills" and repo_root.parent != repo_root:
                repo_root = repo_root.parent
            if repo_root.name == "skills":
                repo_root = repo_root.parent
            candidate = repo_root / loc
            if not candidate.exists():
                breaches.append(
                    f"Origin locator names {loc!r} which does not exist in "
                    "this repository"
                )

    return breaches


def _is_exempt(name: str) -> bool:
    """Return True if *name* is a test/build-support file exempt from reachability."""
    import fnmatch
    if name in _EXEMPTION_DIRS or name in _SKIP_DIRS:
        return True
    if name.startswith("."):
        return True
    for pat in _EXEMPTION_PATTERNS:
        if fnmatch.fnmatch(name, pat):
            return True
    return False


def _extract_local_links(text: str) -> list[str]:
    """Return relative link targets from markdown link syntax in *text*.

    Only ``[text](target)`` and ``![alt](target)`` patterns are considered.
    Fragments (``#section``) and external URLs (``https://…``) are skipped.
    Reference-style link definitions are also scanned.
    """
    links: list[str] = []
    for m in re.finditer(r"!?\[[^\]]*\]\(([^)]+)\)", text):
        target = m.group(1).strip()
        # Drop an optional title: [text](target "title") or [text](target 'title').
        if target[:1] != "<":
            target = target.split()[0] if target else target
        else:
            target = target.strip("<>").split()[0] if target else target
        if not target or target.startswith(("#", "http://", "https://", "mailto:")):
            continue
        target = target.split("#", 1)[0]
        if target:
            links.append(target)
    for m in re.finditer(r"^\[[^\]]+\]:\s+(\S+)", text, re.MULTILINE):
        target = m.group(1).strip()
        if target and not target.startswith(("http://", "https://", "mailto:")):
            target = target.split("#", 1)[0]
            if target:
                links.append(target)
    return links


def _path_exists_case_exact(path: Path) -> bool:
    """True only when *path* exists and every component matches directory entry case.

    ``Path.exists`` alone is not enough on a case-insensitive filesystem: a link
    to ``Bar.md`` would pass when only ``bar.md`` is on disk. Walk each component
    against the real listing so Linux CI and a macOS checkout agree.
    """
    # NOT Path.resolve(): on Windows it returns the real on-disk casing, so a
    # link written 'rEaL.md' comes back as 'Real.md' and the walk below compares
    # the corrected name against itself and always matches. Measured on this host:
    # Path('casetest/rEaL.md').resolve().name == 'Real.md'. os.path.abspath makes
    # the path absolute and normalises separators WITHOUT touching case, which is
    # what a case check needs as input.
    try:
        path = Path(os.path.abspath(path))
    except OSError:
        return False
    if not path.exists():
        return False
    current = path
    parts: list[str] = []
    while current.parent != current:
        parts.append(current.name)
        current = current.parent
    # current is the root (e.g. '/'). Walk down matching case at each step.
    cursor = current
    for name in reversed(parts):
        try:
            entries = list(cursor.iterdir())
        except OSError:
            return False
        match = next((e for e in entries if e.name == name), None)
        if match is None:
            return False
        cursor = match
    return True


def size_breaches(card: Path) -> list[str]:
    """AGENTS.md: SKILL.md within 400–7,168 bytes.

    Bytes are counted with every CRLF pair normalised to LF (#395), so a
    Windows checkout with core.autocrlf=true gets the same verdict as CI.
    """
    skill = card / "SKILL.md"
    if not skill.is_file():
        return []
    size = len(skill.read_bytes().replace(b"\r\n", b"\n"))
    if size < SKILL_SIZE_MIN:
        return [
            f"SKILL.md is {size} bytes, below the minimum of {SKILL_SIZE_MIN}. "
            "A card that small cannot carry the contract"
        ]
    if size > SKILL_SIZE_MAX:
        return [
            f"SKILL.md is {size} bytes, above the maximum of {SKILL_SIZE_MAX}. "
            "Split or compress before the file outgrows what a reader can hold"
        ]
    return []


def link_breaches(card: Path) -> list[str]:
    """Every relative link in a card's .md files must resolve, matching case."""
    breaches: list[str] = []
    card_root = card.resolve()
    for md in sorted(card.rglob("*.md")):
        if not md.is_file():
            continue
        text = md.read_text(encoding="utf-8", errors="replace")
        for target in _extract_local_links(text):
            joined = md.parent / target
            resolved = joined.resolve()
            # Only require targets that stay inside the card; repo-root links
            # are outside this gate (lychee covers external/HTTP surfaces).
            try:
                resolved.relative_to(card_root)
            except ValueError:
                continue
            # Containment is asked of the RESOLVED path; case is asked of the
            # path as written. Passing `resolved` here is what neutralised this
            # check -- resolve() had already corrected the case it was meant
            # to catch.
            if not _path_exists_case_exact(joined):
                rel = md.relative_to(card)
                breaches.append(f"{rel}: link target does not exist: {target}")
    return breaches


def reachability_breach(card: Path) -> list[str]:
    """Every reader-facing auxiliary reachable from SKILL.md through local links.

    Transitive reachability counts: a file linked from a linked document is
    reachable.  Test/build-support files (test scripts, fixtures, config
    examples) are exempt.  Files appearing only in inventory or index blocks
    do not count as useful reader links.  Link extraction runs on markdown
    only — following links out of ``.py`` would treat ``arr[0](x)`` as markdown.
    """
    skill = card / "SKILL.md"
    if not skill.is_file():
        return []

    card_root = card.resolve()
    reachable: set[Path] = set()
    queue = [skill.resolve()]
    while queue:
        current = queue.pop()
        if current in reachable:
            continue
        if not current.is_file():
            continue
        reachable.add(current)
        if current.suffix.lower() != ".md":
            continue
        text = current.read_text(encoding="utf-8", errors="replace")
        for target in _extract_local_links(text):
            resolved = (current.parent / target).resolve()
            try:
                resolved.relative_to(card_root)
            except ValueError:
                continue
            if resolved.is_file():
                queue.append(resolved)

    unreachables: list[str] = []
    for md in sorted(card.rglob("*.md")):
        if not md.is_file():
            continue
        if md.resolve() in reachable:
            continue
        if _is_exempt(md.name):
            continue
        # Nested paths under an exempt directory (evals/) stay exempt.
        try:
            rel_parts = md.resolve().relative_to(card_root).parts
        except ValueError:
            continue
        if any(part in _EXEMPTION_DIRS for part in rel_parts[:-1]):
            continue
        unreachables.append(md.relative_to(card).as_posix())
    for f in sorted(card.iterdir()):
        if not f.is_file():
            continue
        if f.suffix == ".md":
            continue
        if f.resolve() in reachable:
            continue
        if _is_exempt(f.name):
            continue
        unreachables.append(f.name)
    for d in sorted(card.iterdir()):
        if not d.is_dir():
            continue
        if _is_exempt(d.name):
            continue
        if d.name.startswith("."):
            continue
        has_unreachable = any(
            ff.resolve() not in reachable and not _is_exempt(ff.name)
            for ff in d.rglob("*") if ff.is_file()
        )
        if has_unreachable:
            unreachables.append(d.name + "/")

    if not unreachables:
        return []
    return [
        f"not reachable from SKILL.md through local links: {', '.join(unreachables)}"
    ]


def stale_exemption_breaches(cards: list[Path]) -> list[str]:
    """Exemption patterns must match at least one file across the published tree.

    Patterns are global, not per-card. Checking them per-card false-positives
    every card that simply has no test fixtures of its own. A tree that uses
    no exemptions at all (isolated single-card fixtures) skips this check —
    there is nothing to go stale against. A tree that uses some exemptions
    must not carry patterns that match nothing.
    """
    import fnmatch

    if not cards:
        return []

    def pattern_hits(pat: str) -> bool:
        return any(
            f.is_file() and fnmatch.fnmatch(f.name, pat)
            for card in cards
            for f in card.rglob("*")
        )

    def dir_hits(d_name: str) -> bool:
        return any((card / d_name).is_dir() for card in cards)

    any_exemption_in_use = any(pattern_hits(pat) for pat in _EXEMPTION_PATTERNS) or any(
        dir_hits(d) for d in _EXEMPTION_DIRS
    )
    if not any_exemption_in_use:
        return []

    stale: list[str] = []
    for pat in _EXEMPTION_PATTERNS:
        if not pattern_hits(pat):
            stale.append(pat)
    for d_name in sorted(_EXEMPTION_DIRS):
        if not dir_hits(d_name):
            stale.append(d_name + "/")
    if not stale:
        return []
    return [
        "exemption list names files that no longer exist in any published card: "
        + ", ".join(sorted(stale))
    ]


# AGENTS.md (2026-10-01): every published SKILL.md carries one context pointer
# to its gotchas.md that says when to open it. gotchas.md is the append-only
# ledger, opened on a pointer — not always-loaded — and no discipline that must
# fire rests on it. Measured 2026-09-30: 4 of 14 published cards named their
# gotchas.md at all. The S496 read classification over 1,141 transcripts
# (2026-08-30 to 2026-09-30) found zero model-emitted reads of any published
# card's gotchas.md followed a Skill invocation of that card in the same
# transcript (docs/rule-screens.md, 2026-10-01).
#
# The pointer is a markdown link, not a bare filename mention: reachability is
# the point, and a backticked name is not a path a reader can open.
#
# A pointer tells the reader to open the file and says when (writing-for-agents:
# a context pointer "encodes the condition for reaching it"). The link must be
# the object of an opening verb, and the condition must attach to that verb:
# either straight after the link (`Open [gotchas.md](gotchas.md) when ...`) or
# leading the same sentence (`When ..., open [gotchas.md](gotchas.md)`).
#
# A condition word elsewhere on the link's line is not enough. Until skills#336
# the rule was "any of when|before|whenever|prior to|if on the line", and it
# passed closure-mode's ship criterion "the team can recognize the failure
# modes in [gotchas.md](gotchas.md) before they happen", where `before`
# describes the failure modes and nothing says when to open the file.
_GOTCHAS_LINK: Final[str] = (
    r"(?<!!)\[[^\]]*\]\(\s*<?gotchas\.md>?(?:#[^)\s]*)?(?:\s+[^)]*)?\)"
)
_GOTCHAS_LINK_RE: Final[re.Pattern[str]] = re.compile(_GOTCHAS_LINK)
_OPENING_VERB: Final[str] = r"(?:open|read|consult)"
_CONDITION_WORD: Final[str] = (
    r"(?:when|whenever|before|after|once|if|as soon as|prior to)"
)
_GOTCHAS_POINTER_RE: Final[re.Pattern[str]] = re.compile(
    # verb, link, condition
    rf"\b{_OPENING_VERB}\s+{_GOTCHAS_LINK}\s*,?\s+{_CONDITION_WORD}\s+\S"
    # condition, verb, link, inside one sentence
    rf"|\b{_CONDITION_WORD}\s[^.;:!?]*?,\s*{_OPENING_VERB}\s+{_GOTCHAS_LINK}",
    re.IGNORECASE,
)


def gotchas_pointer_breaches(card: Path) -> list[str]:
    """SKILL.md must carry a when-to-open context pointer to gotchas.md.

    Pointers are reader-facing body prose, not frontmatter: a description is a
    retrieval router and does not tell a loaded card when to open a sibling.
    A missing gotchas.md is already reported as a missing required file;
    saying the pointer is missing too would inflate one defect into two.
    """
    skill = card / "SKILL.md"
    if not skill.is_file():
        return []
    if not (card / "gotchas.md").is_file():
        return []
    text = skill.read_text(encoding="utf-8", errors="replace")
    body = text
    fm = FRONTMATTER_RE.match(text)
    if fm:
        body = text[fm.end():]
    # Scan every line: a card may carry several mentions and one proper
    # pointer. Returning on the first bare link would red-flag a card whose
    # later line says when to open the file. The pointer sits on one line, so
    # a pointer wrapped across two lines is read as a mention.
    linked = False
    for line in body.splitlines():
        if not _GOTCHAS_LINK_RE.search(line):
            continue
        linked = True
        if _GOTCHAS_POINTER_RE.search(line):
            return []
    if linked:
        return [
            "SKILL.md links gotchas.md but no link line says a when-to-open "
            "condition. A mention inside a sentence about something else is "
            "not a pointer. Write one line that tells the reader to open the "
            "file and when: `Open [gotchas.md](gotchas.md) when <condition>. "
            "It records <what the file supplies>.`"
        ]
    return [
        "SKILL.md carries no context pointer to gotchas.md. Every published "
        "card names its gotchas.md with a when-to-open pointer (AGENTS.md, "
        "2026-10-01); S496 measured zero in-use opens of any published "
        "card's gotchas.md across 1,141 transcripts"
    ]


def validate(root: Path) -> None:
    cards = find_cards(root)
    if not cards:
        print(
            f"REJECTED: no published cards found under {root}/skills. "
            "A run that checked nothing is not a pass.",
            file=sys.stderr,
        )
        raise SystemExit(1)

    # Bucket-qualified, not the bare directory name: two buckets may hold a
    # card of the same name, and "half-built: missing gotchas.md" twice over
    # names no file a maintainer can open.
    found: list[tuple[str, str, str]] = []  # (card path, rule kind, detail)
    for card in cards:
        rel = card.relative_to(root).as_posix()
        for kind, details in (
            ("missing", [f"missing {name}" for name in missing_files(card)]),
            ("evidence", evidence_breaches(card)),
            ("always_on_bar", always_on_bar_breaches(card)),
            ("origin_locator", origin_locator_breaches(card)),
            ("description", description_breaches(card)),
            ("size", size_breaches(card)),
            ("link", link_breaches(card)),
            ("reachability", reachability_breach(card)),
            ("gotchas_pointer", gotchas_pointer_breaches(card)),
        ):
            for detail in details:
                found.append((rel, kind, detail))

    allowed = [f for f in found if f in _ALLOWLIST]
    blocking = [f"  - {rel}: {detail}" for rel, kind, detail in found
                if (rel, kind, detail) not in _ALLOWLIST]

    # The allowlist can only shrink. An entry whose breach no longer occurs has
    # been fixed, and the entry must go with it -- otherwise the list keeps
    # exempting a card that no longer needs it, which is how an allowlist rots
    # into a permanent waiver nobody rereads.
    # An entry naming a card that is not in THIS tree is not applicable, not stale.
    # Without this the fixture trees the suite builds would report all fourteen
    # entries as stale, and the shrink check would fire on trees it says nothing
    # about.
    present = {card.relative_to(root).as_posix() for card in cards}
    live = set(found)
    applicable = {entry for entry in _ALLOWLIST if entry[0] in present}
    for entry in sorted(applicable - live):
        blocking.append(
            f"  - allowlist entry no longer applies and must be removed: "
            f"{entry[0]} ({entry[1]}). Recorded {_ALLOWLIST_RECORDED}; "
            f"its exact text no longer appears, so delete or correct the entry."
        )

    # Exemption staleness is tree-wide, never per-card, and is not allowlistable.
    for detail in stale_exemption_breaches(cards):
        blocking.append(f"  - {detail}")

    if allowed:
        print(
            f"ALLOWED: {len(allowed)} pre-existing breach(es) recorded "
            f"{_ALLOWLIST_RECORDED}, not repaired by this gate:",
            file=sys.stderr,
        )
        for rel, kind, detail in allowed:
            print(f"  ~ {rel}: {detail}", file=sys.stderr)

    if blocking:
        for line in blocking:
            print(line, file=sys.stderr)
        print(
            f"REJECTED: {len(blocking)} card contract breach(es) across "
            f"{len(cards)} published card(s).",
            file=sys.stderr,
        )
        raise SystemExit(1)

    print(
        f"PASS: {len(cards)} published card(s), all carry "
        + ", ".join(REQUIRED_FILES)
        + "; every EVIDENCE.md states "
        + " and ".join(REQUIRED_EVIDENCE_ROWS)
        + f"; every description is stated and within {DESCRIPTION_LIMIT} characters"
        + f"; every SKILL.md is between {SKILL_SIZE_MIN} and {SKILL_SIZE_MAX} bytes"
        + "; every local link resolves with case matching"
        + "; every reader-facing auxiliary reachable from SKILL.md"
        + "; every SKILL.md carries a when-to-open pointer to gotchas.md"
        + "; every model-invocable card clears the always-on bar"
        # A PASS line that claims "every SKILL.md is within bounds" while 14 breaches
        # sit on the allowlist is a false statement in the gate's own output. Say what
        # was actually established.
        + (
            f" -- EXCEPT the {len(allowed)} allowlisted breach(es) listed above, "
            f"recorded {_ALLOWLIST_RECORDED} and not repaired by this gate"
            if allowed
            else ""
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=SCRIPT_DIR.parent,
        help="tree to validate (default: this repository)",
    )
    args = parser.parse_args()
    validate(args.root.resolve())


if __name__ == "__main__":
    main()
