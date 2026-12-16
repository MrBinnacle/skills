#!/usr/bin/env python3
"""Contract tests for the README admission lead and evidence census.

THE CENSUS IS DERIVED THROUGH THE EXISTING VALIDATORS, NOT RESTATED HERE.
    Postures come from `validate_scoreboard.evidence_fields` and its closed
    verdict vocabulary; the occasions integer comes from
    `validate_card_files`'s own row regex; the cards come from
    `validate_scoreboard.iter_skill_dirs`. A second parser in this file would be
    a second copy of the two rules that function documents -- skip fenced
    blocks, first occurrence wins -- and the two copies would disagree on
    exactly the records that document their own row format.

    That is not hypothetical. The restated version this replaced read an
    `UNMEASURED` field that merely mentions `SKILL.md` as a measured result, and
    a real `KEEP` verdict written without a trailing period as no result at all.
    It also read fenced example rows as the card's values, and it walked
    `in-progress/`, so parking unshipped work -- which AGENTS.md sanctions --
    demanded a front-page row for a card that was never admitted.
"""
from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import validate_card_files as card_files  # noqa: E402
import validate_scoreboard as scoreboard  # noqa: E402
from private_files import needs  # noqa: E402

ROOT = SCRIPT_DIR.parent
README = ROOT / "README.md"
CATALOG = ROOT / "CATALOG.md"
ADMISSION = ROOT / "ADMISSION.md"
DISPOSITION = ROOT / "dispositions" / "2026-08-15-S295-admission-triage.md"

# The origin tier the README's `origin-trace` posture is keyed to. Checked
# against the scoreboard's closed vocabulary below, so renaming a tier fails
# here instead of silently re-bucketing every card.
ORIGIN_TRACE_TIER = "OBSERVED"
ORIGIN_ROW = "Origin"

FAILURES: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        print(f"ok   {name}")
    else:
        print(f"FAIL {name}{': ' + detail if detail else ''}")
        FAILURES.append(name)


def section(body: str, heading: str) -> str:
    match = re.search(
        rf"(?ms)^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", body
    )
    return match.group(1) if match else ""


def posture(rows: dict[str, str]) -> str:
    """One card's evidence posture, on the scoreboard's closed vocabulary.

    A verdict outside that vocabulary is reported as itself rather than bucketed:
    reading an unknown opening as a result would put a measurement on the front
    page that may never have happened, which is the direction that flatters the
    page.
    """
    for field in scoreboard.CONTROLLED_FIELDS:
        opening = rows.get(field, "").lstrip("* `_").upper()
        if opening.startswith(scoreboard.MEASURED_VERDICTS):
            return "measured"
        if not opening.startswith(scoreboard.UNMEASURED_VERDICTS):
            return f"unrecognised {field}: {rows.get(field, '')[:40]!r}"
    if rows.get(ORIGIN_ROW, "").upper().startswith(ORIGIN_TRACE_TIER):
        return "origin-trace"
    return "unmeasured"


def occasions(rows: dict[str, str]) -> int:
    """The integer that opens the card's occasions row, or -1 if it states none.

    -1 matches no README cell, so a row that does not open with a number fails
    the comparison instead of being silently skipped.
    """
    counted = card_files.COUNT_RE.match(rows.get(card_files.OCCASIONS_ROW, ""))
    return int(counted.group(1)) if counted else -1


ROW_RE = re.compile(
    r"\| \[`([^`]+)`\]\(([^)\n]+)\) \| (measured|origin-trace|unmeasured) \| (\d+) \|"
)


def readme_table(body: str, root: Path) -> dict[str, tuple[str, int]]:
    """Card rows by name. Every line from the separator to the next blank line must be a card row; a row
    it cannot read, a repeated card, a link to another card's record, or a link that is not, byte for byte,
    the record path of a published card under root is an error."""
    # A string match, not is_file(): NTFS ignores case, so skills/Engineering/... is a file on
    # Windows and a dead link on GitHub.
    records = {(card / "EVIDENCE.md").relative_to(root).as_posix() for card in scoreboard.iter_skill_dirs(root)}
    result: dict[str, tuple[str, int]] = {}
    lines = body.splitlines()
    start = next((i for i, ln in enumerate(lines) if re.fullmatch(r"\|?[\s:|-]*-[\s:|-]*", ln)), None)
    if start is None:
        raise ValueError("no table separator line")
    for line in lines[start + 1 :]:
        if not line.strip():
            break
        row = ROW_RE.fullmatch(line)
        if row is None:
            raise ValueError(f"unreadable card row: {line}")
        card, link, stated_posture, count = row.groups()
        if not link.endswith(f"/{card}/EVIDENCE.md"):
            raise ValueError(f"{card} row links {link}, not its own EVIDENCE.md")
        if link not in records or not (root / link).is_file():
            raise ValueError(f"{card} row links {link}, which is not a published card's record")
        if card in result:
            raise ValueError(f"{card} has more than one row")
        result[card] = (stated_posture, int(count))
    return result


def case_table_reader_refuses_bad_rows() -> None:
    head = "| Card | Evidence posture | Occasions counted |\n|---|---|---:|\n"
    good = "| [`a`](skills/x/a/EVIDENCE.md) | measured | 3 |"
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        for card, files in (("a", ("SKILL.md", "EVIDENCE.md")), ("b", ("SKILL.md", "EVIDENCE.md")),
                            ("c", ("EVIDENCE.md",)), ("d", ("SKILL.md",))):
            (root / "skills/x" / card).mkdir(parents=True)
            for name in files:
                (root / "skills/x" / card / name).write_text("x", encoding="utf-8")
        check("a well-formed row is read", readme_table(head + good, root) == {"a": ("measured", 3)})
        bad_link = "not a published card's record"
        for label, text, reason in (
            ("a link to no file", good.replace("skills/x/", "skills/y/"), bad_link),
            ("a case-changed bucket", good.replace("skills/x/", "skills/X/"), bad_link),
            ("a record with no card", good.replace("`a`", "`c`").replace("x/a/", "x/c/"), bad_link),
            ("a card with no record", good.replace("`a`", "`d`").replace("x/a/", "x/d/"), bad_link),
            ("an unreadable row", good + "\n| [`b`](skills/x/b/EVIDENCE.md) | measured | many |", "unreadable card row"),
            ("a repeated card", good + "\n" + good.replace("3", "9"), "more than one row"),
            ("a link to another card", "| [`a`](skills/x/b/EVIDENCE.md) | measured | 3 |", "not its own EVIDENCE.md"),
            ("an unlinked row", good + "\n| `a` | measured | 9 |", "unreadable card row"),
            ("a bold row", good + "\n| **[`b`](skills/x/b/EVIDENCE.md)** | measured | 9 |", "unreadable card row"),
            ("an indented row", good + "\n | [`b`](skills/x/b/EVIDENCE.md) | measured | 9 |", "unreadable card row"),
            ("a row without a leading pipe", good + "\n[`b`](skills/x/b/EVIDENCE.md) | measured | 9 |", "unreadable card row"),
            ("a table with no separator line", head.splitlines()[0] + "\n" + good, "no table separator line"),
        ):
            try:
                readme_table(text if label == "a table with no separator line" else head + text, root)
                why = "read without error"
            except ValueError as error:
                why = str(error)
            check(f"the card table reader refuses {label}", reason in why, why)


def case_admission_method_leads() -> None:
    """The three sections exist, and the policy is linked before the fold.

    RETIRED 2026-09-07 (S425 direction brief, section 7 decision 4): the H2-ORDER
    assertion. It required "## Admission method", "## Card map" and "## Card
    evidence" to be the first three H2 sections, in that order, with no other H2
    before them.

    Why it went. The order lock forced a Reference document to open on the
    collection's internal process, before a stranger had been told what a card
    is or what one costs. Two cross-family reviewers reached that finding
    independently against the shipped page (docs/audit/t1-readme-greenfield-S425/
    RESULTS.md, convergence row C1). A lock that pins section ORDER cannot be
    satisfied and also answer "what is this thing" first, so one of the two had
    to go, and the reader's question outranks the page's table of contents.

    What the lock was FOR survives here, because the reason it existed was never
    the ordering: it was that the admission material must not be buried. The
    replacement asserts the same protection without dictating sequence. All three
    sections must still exist, and the README must link the policy. The 40-line
    limit on that link went on 2026-11-10, when the front page was rewritten to
    open on what the collection is for.

    What did NOT change: every other case in this file. The evidence table still
    has to match every card's EVIDENCE.md, the admission section still has to link
    ADMISSION.md and name both live instruments, the card map still has to name
    all three forms, and the disposition record still has to be linked. Retiring
    an order assertion is not a licence to loosen a fact assertion.
    """
    catalog_body = CATALOG.read_text(encoding="utf-8")
    headings = re.findall(r"^## .+$", catalog_body, re.MULTILINE)
    required = ["## Admission method", "## Card map", "## Card evidence"]
    missing = [heading for heading in required if heading not in headings]
    check(
        "admission method, card map, and card evidence sections all exist",
        not missing,
        f"missing {missing}",
    )
    readme_body = README.read_text(encoding="utf-8")
    check(
        "the README links the admission policy",
        "(ADMISSION.md)" in readme_body,
    )


def case_three_instruments_are_referenced() -> None:
    body = section(CATALOG.read_text(encoding="utf-8"), "Admission method")
    check("admission lead links ADMISSION.md", "[admission policy](ADMISSION.md)" in body)
    check(
        "admission lead names the policy and the screen",
        all(term in body for term in ("admission policy", "screen")),
        body.strip(),
    )
    policy = ADMISSION.read_text(encoding="utf-8")
    table = re.search(r"(?ms)^\| Prefer \| Means \| Lives \|.*?(?=\n\n)", policy)
    # Two instruments, not three. The gate card was the third; it retired on
    # 2026-08-31 (#178) and its row left the table with it. The count is
    # asserted rather than left open so a row cannot be dropped unnoticed.
    check(
        "the naming table remains intact",
        table is not None
        and table.group(0).count("\n|") == 3
        and all(term in table.group(0) for term in ("admission policy", "screen"))
        and "gate card" not in table.group(0),
    )


def case_card_map_names_four_types() -> None:
    body = section(CATALOG.read_text(encoding="utf-8"), "Card map")
    check(
        # Three forms, not four. "Gate" was the fourth, and skill-necessity-gate
        # was the only card of that type; both retired on 2026-08-31 (#178).
        "card map names trap, procedure, and schema",
        all(re.search(rf"\b{kind}\b", body, re.IGNORECASE) for kind in ("trap", "procedure", "schema")),
        body.strip(),
    )


def case_evidence_table_projects_the_card_rows() -> None:
    # A row the reader refuses raises ValueError, whose message names the row.
    table = readme_table(section(CATALOG.read_text(encoding="utf-8"), "Card evidence"), ROOT)
    check(
        "the origin-trace posture is keyed to a tier the scoreboard recognises",
        ORIGIN_TRACE_TIER in scoreboard.ORIGIN_TIERS,
        f"{ORIGIN_TRACE_TIER} not in {scoreboard.ORIGIN_TIERS}",
    )
    wanted = scoreboard.CONTROLLED_FIELDS + (ORIGIN_ROW, card_files.OCCASIONS_ROW)
    expected: dict[str, tuple[str, int]] = {}
    # Published cards only, by the same walk the scoreboard's `N admitted` uses:
    # a row for an unshipped `in-progress/` card would claim an admission that
    # never happened.
    for card in scoreboard.iter_skill_dirs(ROOT):
        evidence = card / "EVIDENCE.md"
        if not evidence.is_file():
            expected[card.name] = ("no EVIDENCE.md", -1)
            continue
        rows = scoreboard.evidence_fields(evidence, wanted)
        expected[card.name] = (posture(rows), occasions(rows))
    check(
        "per-card table matches each EVIDENCE.md posture and occasion count",
        table == expected,
        f"expected {expected}; got {table}",
    )


def case_disposition_is_linked() -> None:
    body = CATALOG.read_text(encoding="utf-8")
    target = "dispositions/2026-08-15-S295-admission-triage.md"
    check("CATALOG names the S295 disposition record", f"]({target})" in body or f"`{target}`" in body)


@needs("dispositions/2026-08-15-S295-admission-triage.md")
def case_linked_disposition_exists() -> None:
    check("the linked disposition record exists", DISPOSITION.is_file())


def case_public_copy_avoids_banned_vocabulary() -> None:
    for label, path in (("README", README), ("CATALOG", CATALOG)):
        body = path.read_text(encoding="utf-8")
        banned = re.findall(
            r"\b(?:earned|grandiose|grandiosity|perhaps|possibly|arguably)\b|readers may conclude",
            body,
            re.IGNORECASE,
        )
        check(f"{label} contains no banned vocabulary", not banned, str(sorted(set(banned))))


def main() -> None:
    case_admission_method_leads()
    case_three_instruments_are_referenced()
    case_card_map_names_four_types()
    case_table_reader_refuses_bad_rows()
    case_evidence_table_projects_the_card_rows()
    case_disposition_is_linked()
    case_linked_disposition_exists()
    case_public_copy_avoids_banned_vocabulary()
    print("")
    if FAILURES:
        print(f"FAILED: {len(FAILURES)} case(s): {', '.join(FAILURES)}")
        raise SystemExit(1)
    print("PASS: README admission lead matches the card ledger")


if __name__ == "__main__":
    main()
