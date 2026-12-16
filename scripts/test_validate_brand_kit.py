#!/usr/bin/env python3
"""Suite for validate_brand_kit.py.

Every rejection runs the real entrypoint against a real temporary tree. No
poison fixture is checked in: a violating asset committed under `assets/` would
sit inside the guarded set and turn the real run permanently red, which is the
hole an exclusion list opens.

EACH FIXTURE FAILS ON ONE ASSERTION, AND THE SUITE PROVES IT
    Every tree below is a single mutation of the conforming baseline in
    `baseline_tree`, and every breach case asserts the breach COUNT as well as
    the message. The checker collects all three checks' violations before it
    reports, so a fixture red for two reasons would stay red if the check under
    test were deleted -- the count is what rules that out.

THE SCOPE BOUNDARY MOVED, AND THE FIXTURE THAT PINNED IT IS NOW ITS CONTROL
    `case_readme_body_prose_passes` used to be first, asserting that a banned
    word in README BODY prose PASSED. The operator ruling of 2026-09-06 - one
    word list, all repositories, every single line of prose, the same rules -
    made that assertion wrong, so it was inverted rather than deleted:
    `case_markdown_prose_with_a_banned_word_rejected` now asserts the opposite,
    and it is still first. A scope boundary needs a fixture on it whichever side
    the boundary sits.

    The two exclusions the ruling left standing have a fixture each,
    `case_quarantine_document_excluded` and `case_changelog_excluded`, because an
    exclusion nothing tests is an exclusion that can widen by accident.

NON-VACUITY IS PROVEN TWICE
    Once against the temporary trees, where a scanner that returned nothing
    would fail every rejection case. And once against the LIVE tree, by
    `case_live_svg_scanner_sees_real_copy`, ported from the sibling
    instrument's meta-test: it asserts the scanner reads actual text out of the
    shipped assets. Two of the three checks guard an ABSENCE -- no banned word,
    no hash mismatch -- so a scanner that had gone blind would look exactly like
    a repository in good order.
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
import subprocess
import sys
import tempfile
import zlib
from copy import deepcopy
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
CHECKER = SCRIPT_DIR / "validate_brand_kit.py"
REPO_ROOT = SCRIPT_DIR.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "tests.yml"

sys.path.insert(0, str(SCRIPT_DIR))
import validate_brand_kit as kit  # noqa: E402
from private_files import needs  # noqa: E402

FAILURES: list[str] = []

# Anchored on "REJECTED: " so a count merely ENDING in 1 (11, 21, ...) cannot
# satisfy the single-reason guard.
ONE_BREACH = "REJECTED: 1 brand kit breach(es)"

# The sibling instrument's semantic palette. Neither banner may wear it.
INSTRUMENT_PALETTE = ("#3fb950", "#2da44e", "#d29922", "#58a6ff", "#adb78c")

BASELINE_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="40" role="img"'
    ' aria-label="skills - the inventory">\n'
    '  <text x="4" y="20" fill="#e6edf3">Every card states what it cost.</text>\n'
    "</svg>\n"
)

# The baseline carries no banned word anywhere, headings or body. It used to
# carry two in its body, as the evidence that body prose was out of scope; under
# the 2026-09-06 ruling that same body is in scope, so a baseline carrying them
# would make every fixture below red for a second reason and destroy the breach
# counts the suite asserts.
BASELINE_README = (
    "# The collection\n\n"
    "The apostrophe rule here is what the parser depends on, and the retry budget is stated.\n"
    "Both sentences are working documentation, and both are now in scope.\n\n"
    "## Admission method\n\n"
    "A card is admitted by the gate.\n"
)

BASELINE_PACKAGE = {
    "name": "mrbinnacle-skills",
    "description": "A small, evidence-backed collection of agent skills.",
}

# Written out rather than read from assets/tokens.json, for the reason
# `baseline_tokens` gives. The live pattern is checked against the live page
# by `case_live_site_is_a_claim_surface`.
BASELINE_CLAIM_PATTERN: dict[str, Any] = {
    "claim": "C2",
    "regex": r"\bPi\b[^.\n]{0,80}(?i:\b(?:primary|first|main)\b)",
    "why": "Pi is the direction, not a delivered runtime.",
    "must_match": ["Pi is the runtime this work targets first."],
    "must_not_match": ["There is no tested Pi install yet."],
    "lifted_by_receipt": "docs/product/receipts/*-pi-install*.md",
}

BASELINE_SITE = (
    "<!DOCTYPE html>\n<html lang=\"en\"><head>\n"
    '<meta name="description" content="Records of agent failures.">\n'
    "<style>p { color: inherit; }</style>\n"
    "</head><body>\n"
    "<!-- a comment is not copy -->\n"
    '<img src="x.png" alt="the receipt glyph">\n'
    "<p>Every card states what it cost.</p>\n"
    "</body></html>\n"
)


BASELINE_WORDS = ["earn", "curated", "load-bearing", "robust", "unlock"]


def word_list_digest(words: list[str]) -> str:
    """The published digest, recomputed here rather than imported from the checker.

    Calling `kit.word_list_digest` would make every fixture agree with the
    checker by construction, which is the same defect `baseline_tokens` avoids by
    not reading assets/tokens.json: the fixture would stop being evidence that
    the contract is the one the token file states.
    """
    return hashlib.sha256(json.dumps(words, separators=(",", ":")).encode()).hexdigest()


def baseline_tokens() -> dict[str, Any]:
    """The conforming baseline. Every fixture below mutates exactly one thing.

    Written out here rather than read from assets/tokens.json: a baseline taken
    from the tree under test would pass by construction and stop being evidence
    that the contract is the one the checker states.
    """
    return {
        "version": "9.9.9",
        "color": {
            "structural": {
                "repo.ink": {"value": "#E6EDF3", "role": "Primary text"},
            },
            # #256: the declared-hex surfaces are data. The baseline declares
            # only the SVG surface, because the baseline tree ships no
            # stylesheet and a surface matching nothing is a refusal.
            "declared_hex_surfaces": {
                "surfaces": [
                    {"kind": "svg_hex", "glob": "assets/*.svg"},
                ]
            },
        },
        "copy": {
            "words_to_avoid": list(BASELINE_WORDS),
            "words_to_avoid_digest": {
                "algorithm": "sha256",
                "sha256": word_list_digest(BASELINE_WORDS),
            },
            "words_to_avoid_scope": "Every line of prose, and the public asset copy.",
            "words_to_avoid_surfaces": {
                "surfaces": [
                    {"kind": "svg_copy", "glob": "assets/*.svg"},
                    {"kind": "markdown_headings", "glob": "README.md"},
                    {
                        "kind": "json_string_field",
                        "glob": "package.json",
                        "field": "description",
                    },
                    {
                        "kind": "markdown_prose",
                        "glob": "**/*.md",
                        "exclude": ["_quarantine/**", "CHANGELOG.md"],
                    },
                ]
            },
        },
        "public_claims": {
            "surfaces": [
                {"kind": "svg_copy", "glob": "assets/*.svg"},
                {"kind": "markdown_prose", "glob": "README.md"},
                {
                    "kind": "json_string_field",
                    "glob": "package.json",
                    "field": "description",
                },
            ],
            "patterns": [deepcopy(BASELINE_CLAIM_PATTERN)],
        },
        "asset_pairs": {
            "pairs": [],
            "pairs_pending": "No source ships yet.",
        },
    }


# A note that reads as a grant of permission rather than as historical context
# (#265). Deliberately over-broad: a false positive costs one reworded note, a
# false negative ships a documented rule the build does not honour.
_PERMISSION_WORDING = re.compile(
    r"\b(permitted|permissible|allowed|allowable|acceptable|exempt|"
    r"may (?:be )?use[ds]?|you may|is fine|is ok)\b",
    re.IGNORECASE,
)


def _reads_as_a_permission(note: str) -> bool:
    return bool(_PERMISSION_WORDING.search(note))


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        print(f"ok   {name}")
    else:
        print(f"FAIL {name}{': ' + detail if detail else ''}")
        FAILURES.append(name)


def run_checker(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECKER), "--root", str(root)],
        capture_output=True,
        text=True,
    )


def git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        check=True,
    )


def stage(root: Path) -> None:
    """Put everything currently in the tree into the index.

    #267: the checker selects the tracked set, so a fixture file that is never
    staged is a file the checker does not read. A case that writes a surface
    AFTER `baseline_tree` must call this, or its fixture is silently vacuous.
    """
    git(root, "add", "-A")


def init_repo(root: Path) -> None:
    """A real repository, because the checker refuses a tree git cannot describe.

    `user.*` and `commit.gpgsign` are set locally so the fixture does not read
    the developer's global configuration. Nothing is committed: `git ls-files`
    reads the INDEX, so staging is enough and a commit would only be slower.
    """
    git(root, "init", "--quiet", "--initial-branch=main")
    git(root, "config", "user.email", "fixture@example.invalid")
    git(root, "config", "user.name", "fixture")
    git(root, "config", "commit.gpgsign", "false")


def baseline_tree(
    root: Path,
    *,
    tokens: dict[str, Any] | None = None,
    svg: str = BASELINE_SVG,
    svg_name: str = "banner.svg",
    readme: str = BASELINE_README,
    package: dict[str, Any] | None = None,
    extra_assets: dict[str, bytes] | None = None,
) -> Path:
    """A conforming tree: one token file, one SVG asset, a README, a package.

    The tree is a git repository with every surface staged. Before #267 it was
    a bare directory, which was adequate while the checker chose files by
    walking the filesystem and is not adequate now: a tree with no index is a
    tree the checker REFUSES to scan, not one it finds clean.
    """
    assets = root / "assets"
    assets.mkdir(parents=True)
    (assets / "tokens.json").write_text(
        json.dumps(baseline_tokens() if tokens is None else tokens, indent=2),
        encoding="utf-8",
    )
    if svg is not None:
        (assets / svg_name).write_text(svg, encoding="utf-8")
    (root / "README.md").write_text(readme, encoding="utf-8")
    (root / "package.json").write_text(
        json.dumps(BASELINE_PACKAGE if package is None else package, indent=2),
        encoding="utf-8",
    )
    for name, blob in (extra_assets or {}).items():
        (assets / name).write_bytes(blob)
    init_repo(root)
    stage(root)
    return root


def expect_pass(name: str, root: Path) -> None:
    result = run_checker(root)
    check(
        name,
        result.returncode == 0 and result.stdout.startswith("PASS:"),
        f"rc={result.returncode} out={result.stdout.strip()!r} err={result.stderr.strip()!r}",
    )


def expect_breaches(
    name: str,
    root: Path,
    expected: int,
    *substrings: str,
    absent: tuple[str, ...] = (),
) -> None:
    """Assert an exact breach count, the messages present, and the messages absent.

    The count is the single-reason guard: a fixture red for two reasons would
    stay red if the check under test were deleted. `absent` is what separates
    two surfaces that read the same file - a banned word in README body prose
    must be reported by the prose surface and NOT by the headings surface.
    """
    result = run_checker(root)
    marker = f"REJECTED: {expected} brand kit breach(es)"
    missing = [item for item in substrings if item not in result.stderr]
    unwanted = [item for item in absent if item in result.stderr]
    check(
        name,
        result.returncode == 1
        and marker in result.stderr
        and not missing
        and not unwanted,
        f"rc={result.returncode} missing={missing!r} unwanted={unwanted!r} "
        f"err={result.stderr.strip()!r}",
    )


def expect_one_breach(name: str, root: Path, *substrings: str) -> None:
    expect_breaches(name, root, 1, *substrings)


def expect_refusal(name: str, root: Path, *substrings: str) -> None:
    """A refusal is an input problem, so it carries no breach count."""
    result = run_checker(root)
    missing = [item for item in substrings if item not in result.stderr]
    check(
        name,
        result.returncode == 1 and "REJECTED: " in result.stderr and not missing,
        f"rc={result.returncode} missing={missing!r} err={result.stderr.strip()!r}",
    )


# --------------------------------------------------------------------------
# File selection (#267). The checker reads what this repository tracks.
#
# These four are one control in four directions. The defect they pin was not
# that a banned word went unreported; it was that a file NOBODY PUBLISHES was
# reported, over and over, on every developer machine and never in CI. So the
# positive case matters as much as the negative ones: a fix that simply stopped
# scanning would pass three of these four and fail the third.
# --------------------------------------------------------------------------
def case_untracked_markdown_is_not_scanned(tmp: Path) -> None:
    """The probe from the ticket, run as a fixture."""
    root = baseline_tree(tmp)
    (root / "UNTRACKED-PROBE.md").write_text(
        "This parser is robust.\n", encoding="utf-8"
    )
    expect_pass("an untracked markdown file is not scanned", root)


def case_gitignored_markdown_is_not_scanned(tmp: Path) -> None:
    """Ignored is a second class of untracked, and it is the larger one.

    Measured on the live tree at the time of the fix: 54 breaches, 48 of them
    under `.sandcastle/worktrees/` and 6 under `node_modules/`. Both are
    ignored, neither is tracked, and no commit here can change either.
    """
    root = baseline_tree(tmp)
    (root / ".gitignore").write_text("scratch/\n", encoding="utf-8")
    scratch = root / "scratch"
    scratch.mkdir()
    (scratch / "note.md").write_text("A robust note.\n", encoding="utf-8")
    stage(root)
    expect_pass("a gitignored markdown file is not scanned", root)


def case_tracked_markdown_is_still_scanned(tmp: Path) -> None:
    """Non-vacuity, and the direction the other three cannot prove.

    Same word, same surface, same tree shape as the two cases above. The only
    difference is that git knows about the file. A selection change that
    narrowed too far - or a scanner that had gone blind - passes those two and
    fails this one.
    """
    root = baseline_tree(tmp)
    (root / "TRACKED-PROBE.md").write_text(
        "This parser is robust.\n", encoding="utf-8"
    )
    stage(root)
    expect_one_breach(
        "a tracked markdown file carrying the same word is still reported",
        root,
        "TRACKED-PROBE.md:prose",
        "robust",
    )


def case_selection_refuses_when_the_tracked_set_cannot_be_read(tmp: Path) -> None:
    """No index, no scan - and say so rather than reporting a clean run.

    A tree git cannot describe is the one case where falling back to a walk is
    tempting. It is also the one case where a fallback is worst: the checker
    would run a DIFFERENT check under the same name, and print PASS for it.
    """
    root = baseline_tree(tmp)
    (root / ".git").rename(root / "git-moved-aside")
    # The substring is the one the REFUSAL LANE prints and no other message
    # does. "tracked set" alone would also match the "matched no tracked file"
    # refusal, so a mutant that returned an empty set instead of raising would
    # still turn this case green - killed by the wrong mechanism, which is the
    # failure this assertion is written to avoid.
    expect_refusal(
        "the checker refuses a tree whose tracked set it cannot read",
        root,
        "falling back to a filesystem walk",
    )


# --------------------------------------------------------------------------
# The scope boundary. First, on purpose - now on the other side of itself.
# --------------------------------------------------------------------------
def case_markdown_prose_with_a_banned_word_rejected(tmp: Path) -> None:
    """A banned word in markdown BODY prose is refused.

    THIS FIXTURE WAS INVERTED. It read `case_readme_body_prose_passes` and
    asserted that the baseline README's body, which carried `load-bearing` and
    `robust`, PASSED - because the token file declared body prose out of scope
    and the words appeared in working documentation on purpose. The operator
    ruled on 2026-09-06: one voice, one word list, all repositories, every
    single line of prose, the same rules. MrBinnacle/skills#261 carries the
    ruling and the 25-line rewrite it forced.

    It was inverted rather than deleted because the boundary still needs a
    fixture standing on it. A poison control that has never been watched fail is
    not a control, so the flip was demonstrated both ways: red against the
    checker before the markdown_prose surface was read, green after.
    """
    readme = BASELINE_README + "\nThe apostrophe rule here is load-bearing.\n"
    expect_breaches(
        "a banned word in markdown body prose rejected",
        baseline_tree(tmp, readme=readme),
        1,
        "README.md:prose",
        "banned word 'load-bearing'",
    )


def case_readme_heading_rejected(tmp: Path) -> None:
    """A README heading is inside BOTH markdown surfaces, so it reports twice.

    The prose surface reads whole documents and the headings surface reads the
    front page's headings, so this line is a breach on each. Both labels are
    asserted: deleting either check drops the count to one and reddens this.
    """
    readme = BASELINE_README.replace("## Admission method", "## Skills that earn their keep")
    expect_breaches(
        "readme heading with a banned word rejected",
        baseline_tree(tmp, readme=readme),
        2,
        "README.md:headings",
        "README.md:prose",
        "banned word 'earn'",
    )


def case_body_prose_is_reported_as_prose_not_as_a_heading(tmp: Path) -> None:
    """The discriminator between the two markdown surfaces.

    A banned word two lines below a clean heading is one breach, on the prose
    surface. If the headings surface also reported it, the heading scan would be
    reading whole files and its line numbers would be meaningless.
    """
    readme = BASELINE_README + "\n### A clean heading\n\nMore curated notes here.\n"
    expect_breaches(
        "body prose below a clean heading is a prose breach only",
        baseline_tree(tmp, readme=readme),
        1,
        "README.md:prose",
        "banned word 'curated'",
        absent=("README.md:headings",),
    )


def case_prose_line_number_is_the_line_number_in_the_file(tmp: Path) -> None:
    """A breach after a fenced block reports its real line.

    The fence remover for the prose surface blanks fenced lines instead of
    dropping them. Dropping them would shift every later line number by the
    length of the fence and send a reader to the wrong line of a long card.
    """
    readme = BASELINE_README + (
        "\n```bash\necho one\necho two\necho three\n```\n\nMore curated notes here.\n"
    )
    expected_line = readme.splitlines().index("More curated notes here.") + 1
    expect_breaches(
        "a prose breach reports its line number in the file",
        baseline_tree(tmp, readme=readme),
        1,
        "README.md:prose",
        f"at line {expected_line} of the",
    )


def case_fenced_code_is_out_of_both_markdown_surfaces(tmp: Path) -> None:
    """A banned word inside a fence passes: a fence holds code, not prose.

    Cross-review reproduced the false breach on the headings surface: a fenced
    '# earn ...' line read as a heading. The prose surface skips fences for the
    same reason and one more - inside a fence a banned word is often the name of
    a real command, field or file rather than a claim about one.
    """
    readme = BASELINE_README + (
        "\n```bash\n# earn a receipt for every run\necho done\n```\n"
    )
    expect_pass("a banned word in fenced code passes", baseline_tree(tmp, readme=readme))


def case_setext_heading_rejected(tmp: Path) -> None:
    """A setext heading is part of the headings surface, same as ATX.

    Cross-review reproduced the miss: 'Skills that earn their keep' underlined
    with equals signs passed while the same words behind '##' were refused. It
    is now a breach on the prose surface too; both labels are asserted.
    """
    readme = BASELINE_README + "\nSkills that earn their keep\n====\n"
    expect_breaches(
        "setext heading with a banned word rejected",
        baseline_tree(tmp, readme=readme),
        2,
        "README.md:headings",
        "README.md:prose",
        "banned word 'earn'",
    )


# --------------------------------------------------------------------------
# The two exclusions the ruling left standing.
# --------------------------------------------------------------------------
def case_quarantine_document_excluded(tmp: Path) -> None:
    """_quarantine/ holds frozen candidates, so a rule reddening on one would
    demand an edit the repository forbids."""
    root = baseline_tree(tmp)
    candidate = root / "_quarantine" / "a-candidate"
    candidate.mkdir(parents=True)
    (candidate / "SKILL.md").write_text("# Frozen\n\nA robust candidate.\n", encoding="utf-8")
    expect_pass("a banned word inside _quarantine passes", root)


def case_changelog_excluded(tmp: Path) -> None:
    """CHANGELOG.md records what shipped under the wording in force at the time,
    so rewriting an entry would falsify the record the file exists to keep."""
    root = baseline_tree(tmp)
    (root / "CHANGELOG.md").write_text(
        "# Changelog\n\n- A curated release note.\n", encoding="utf-8"
    )
    expect_pass("a banned word inside CHANGELOG.md passes", root)


def case_exclusion_removing_every_file_refused(tmp: Path) -> None:
    """A surface excluded down to nothing is a check that runs on nothing."""
    tokens = baseline_tokens()
    tokens["copy"]["words_to_avoid_surfaces"]["surfaces"][3]["exclude"] = ["**"]
    expect_refusal(
        "an exclude list that removes every file is refused",
        baseline_tree(tmp, tokens=tokens),
        "removed every one of them",
    )


# --------------------------------------------------------------------------
# The published digest of the word list.
# --------------------------------------------------------------------------
def case_stale_word_list_digest_refused(tmp: Path) -> None:
    """The drift contract MrBinnacle/skill-harness#462 vendors this list against.

    A digest that no longer names the list on disk would have the sibling compare
    against a list that does not exist, so the disagreement is a refusal here
    rather than a breach: the token file's own inputs are wrong.
    """
    tokens = baseline_tokens()
    tokens["copy"]["words_to_avoid_digest"]["sha256"] = "0" * 64
    expect_refusal(
        "a published digest that disagrees with the list is refused",
        baseline_tree(tmp, tokens=tokens),
        "was edited without re-recording the digest",
    )


def case_missing_word_list_digest_refused(tmp: Path) -> None:
    tokens = baseline_tokens()
    del tokens["copy"]["words_to_avoid_digest"]
    expect_refusal(
        "a token file publishing no digest is refused",
        baseline_tree(tmp, tokens=tokens),
        "copy.words_to_avoid_digest is missing",
    )


def case_malformed_package_json_refused(tmp: Path) -> None:
    """A surface that does not parse is a typed refusal, not a traceback."""
    root = baseline_tree(tmp)
    (root / "package.json").write_text('{"description": ,}\n', encoding="utf-8")
    expect_refusal(
        "a malformed package.json is a typed refusal",
        root,
        "package.json is not valid JSON",
    )


# --------------------------------------------------------------------------
# SVG copy: the half a regex over <text> would miss.
# --------------------------------------------------------------------------
def case_aria_label_only_rejected(tmp: Path) -> None:
    """The only violation lives in an aria-label. A <text>-only check passes it."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" role="img"'
        ' aria-label="A curated collection">\n'
        '  <text x="4" y="20" fill="#e6edf3">Every card states what it cost.</text>\n'
        "</svg>\n"
    )
    expect_one_breach(
        "banned word in an aria-label rejected",
        baseline_tree(tmp, svg=svg),
        "assets/banner.svg:svg-copy",
        "banned word 'curated'",
    )


def case_text_element_rejected(tmp: Path) -> None:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="skills">\n'
        '  <text x="4" y="20" fill="#e6edf3">Skills that unlock the agent.</text>\n'
        "</svg>\n"
    )
    expect_one_breach(
        "banned word in a text element rejected",
        baseline_tree(tmp, svg=svg),
        "banned word 'unlock'",
    )


def case_title_and_desc_scanned(tmp: Path) -> None:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="skills">\n'
        "  <desc>A robust inventory.</desc>\n"
        '  <text x="4" y="20" fill="#e6edf3">Every card states what it cost.</text>\n'
        "</svg>\n"
    )
    expect_one_breach(
        "banned word in a desc element rejected",
        baseline_tree(tmp, svg=svg),
        "banned word 'robust'",
    )


def case_word_split_across_tspans_rejected(tmp: Path) -> None:
    """itertext() reassembles copy a regex over element bodies reads as fragments."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="skills">\n'
        '  <text x="4" y="20" fill="#e6edf3">A <tspan>load-bearing</tspan> claim.</text>\n'
        "</svg>\n"
    )
    expect_one_breach(
        "banned word split across tspans rejected",
        baseline_tree(tmp, svg=svg),
        "banned word 'load-bearing'",
    )


def case_word_containing_a_banned_word_passes(tmp: Path) -> None:
    """Nearest-legitimate. 'learn' contains 'earn'; 'unlockable' contains 'unlock'."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" role="img"'
        ' aria-label="What the records learn">\n'
        '  <text x="4" y="20" fill="#e6edf3">An unlockable state, not load bearing.</text>\n'
        "</svg>\n"
    )
    expect_pass("a longer word containing a banned word passes", baseline_tree(tmp, svg=svg))


def case_package_description_rejected(tmp: Path) -> None:
    package = dict(BASELINE_PACKAGE, description="A curated collection of agent skills.")
    expect_one_breach(
        "banned word in the repository description rejected",
        baseline_tree(tmp, package=package),
        "package.json:description",
        "banned word 'curated'",
    )


def case_ban_list_is_data(tmp: Path) -> None:
    """Adding a word is a data edit. Nothing in the checker names any word.

    The digest is re-recorded with it. That is the contract working, not a
    workaround: editing the list without re-recording is what
    `case_stale_word_list_digest_refused` proves is refused.
    """
    tokens = baseline_tokens()
    tokens["copy"]["words_to_avoid"].append("inventory")
    tokens["copy"]["words_to_avoid_digest"]["sha256"] = word_list_digest(
        tokens["copy"]["words_to_avoid"]
    )
    expect_one_breach(
        "a word added only to the token file is enforced",
        baseline_tree(tmp, tokens=tokens),
        "banned word 'inventory'",
    )


# --------------------------------------------------------------------------
# Hash pairs.
# --------------------------------------------------------------------------
def _pair_tokens(source_blob: bytes, export_blob: bytes) -> dict[str, Any]:
    tokens = baseline_tokens()
    tokens["asset_pairs"] = {
        "pairs": [
            {
                "source": "assets/preview.svg",
                "export": "assets/preview.png",
                "source_sha256": hashlib.sha256(source_blob).hexdigest(),
                "export_sha256": hashlib.sha256(export_blob).hexdigest(),
            }
        ]
    }
    return tokens


PAIR_SOURCE = (
    '<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="preview">\n'
    '  <text x="4" y="20" fill="#e6edf3">Admitted, measured, retired.</text>\n'
    "</svg>\n"
).encode("utf-8")
PAIR_EXPORT = b"\x89PNG\r\n\x1a\n-not-a-real-raster-"


def case_matching_pair_passes(tmp: Path) -> None:
    root = baseline_tree(
        tmp,
        tokens=_pair_tokens(PAIR_SOURCE, PAIR_EXPORT),
        extra_assets={"preview.svg": PAIR_SOURCE, "preview.png": PAIR_EXPORT},
    )
    expect_pass("a pair whose hashes match passes", root)


def case_stale_export_rejected(tmp: Path) -> None:
    """The defeat this check exists for: the source is edited, the export is not."""
    edited = PAIR_SOURCE.replace(b"Admitted", b"Admitted anew")
    root = baseline_tree(
        tmp,
        tokens=_pair_tokens(PAIR_SOURCE, PAIR_EXPORT),
        extra_assets={"preview.svg": edited, "preview.png": PAIR_EXPORT},
    )
    expect_one_breach(
        "an edited source with a stale export rejected",
        root,
        "assets/preview.svg: recorded hash disagrees",
    )


def case_edited_export_rejected(tmp: Path) -> None:
    root = baseline_tree(
        tmp,
        tokens=_pair_tokens(PAIR_SOURCE, PAIR_EXPORT),
        extra_assets={"preview.svg": PAIR_SOURCE, "preview.png": PAIR_EXPORT + b"x"},
    )
    expect_one_breach(
        "an edited export rejected",
        root,
        "assets/preview.png: recorded hash disagrees",
    )


def case_missing_pair_half_rejected(tmp: Path) -> None:
    root = baseline_tree(
        tmp,
        tokens=_pair_tokens(PAIR_SOURCE, PAIR_EXPORT),
        extra_assets={"preview.svg": PAIR_SOURCE},
    )
    expect_one_breach(
        "a pair half that does not exist rejected",
        root,
        "assets/preview.png' does not exist",
    )


def case_empty_pairs_with_no_reason_refused(tmp: Path) -> None:
    """A freshness check over zero pairs is vacuous. The emptiness is declared."""
    tokens = baseline_tokens()
    tokens["asset_pairs"] = {"pairs": []}
    expect_refusal(
        "empty pair list with no stated reason refused",
        baseline_tree(tmp, tokens=tokens),
        "records no pair and states no reason",
    )


# --------------------------------------------------------------------------
# Declared hexes.
# --------------------------------------------------------------------------
def case_undeclared_hex_rejected(tmp: Path) -> None:
    svg = BASELINE_SVG.replace("#e6edf3", "#3fb950")
    expect_one_breach(
        "an undeclared hex rejected",
        baseline_tree(tmp, svg=svg),
        "undeclared hex #3fb950",
    )


def _tokens_with_css_surface() -> dict[str, Any]:
    tokens = baseline_tokens()
    tokens["color"]["declared_hex_surfaces"]["surfaces"].append(
        {"kind": "css_hex", "glob": "site/*.css"}
    )
    return tokens


def _tree_with_stylesheet(tmp: Path, css: str) -> Path:
    root = baseline_tree(tmp, tokens=_tokens_with_css_surface())
    site = root / "site"
    site.mkdir(parents=True, exist_ok=True)
    (site / "style.css").write_text(css, encoding="utf-8")
    stage(root)
    return root


def case_css_undeclared_hex_rejected(tmp: Path) -> None:
    """#256: the stylesheet joins the declared-hex check.

    Before this, `site/style.css` drew every value from the token file and
    nothing verified it. The page is where a stranger meets the colour, so a
    hex reaching them through CSS is the same claim as one reaching them
    through an asset.
    """
    expect_one_breach(
        "an undeclared hex in the stylesheet rejected",
        _tree_with_stylesheet(tmp, ":root { --ink: #3fb950; }\n"),
        "undeclared hex #3fb950",
    )


def case_css_hex_in_a_comment_ignored(tmp: Path) -> None:
    """A hex in a comment paints nothing, exactly as in the SVG scanner.

    The SVG path gets this free from ElementTree discarding comments. CSS has
    no parser here, so `css_hexes` strips `/* ... */` first. Without that, a
    note recording why a colour was removed would be refused as the colour.
    """
    root = _tree_with_stylesheet(
        tmp,
        "/* #3fb950 belongs to the sibling instrument and is not used here. */\n"
        ":root { --ink: #e6edf3; }\n",
    )
    result = run_checker(root)
    check(
        "a hex inside a CSS comment is not a shipped colour",
        result.returncode == 0,
        result.stdout + result.stderr,
    )


def case_unknown_hex_surface_kind_refused(tmp: Path) -> None:
    """A declared surface nothing reads is a check that never runs."""
    tokens = baseline_tokens()
    tokens["color"]["declared_hex_surfaces"]["surfaces"] = [
        {"kind": "sass_hex", "glob": "assets/*.svg"},
    ]
    expect_refusal(
        "an unknown declared-hex surface kind refused",
        baseline_tree(tmp, tokens=tokens),
        "is not one this script",
    )


def case_hex_surface_matching_nothing_refused(tmp: Path) -> None:
    """The vacuity guard: a glob matching no file is a check over nothing."""
    tokens = baseline_tokens()
    tokens["color"]["declared_hex_surfaces"]["surfaces"] = [
        {"kind": "svg_hex", "glob": "assets/*.svg"},
        {"kind": "css_hex", "glob": "site/*.css"},
    ]
    expect_refusal(
        "a declared-hex surface matching no file refused",
        baseline_tree(tmp, tokens=tokens),
        "matched no tracked file",
    )


def case_missing_hex_surface_block_refused(tmp: Path) -> None:
    tokens = baseline_tokens()
    del tokens["color"]["declared_hex_surfaces"]
    expect_refusal(
        "a token file declaring no hex surface refused",
        baseline_tree(tmp, tokens=tokens),
        "color.declared_hex_surfaces is missing",
    )


@needs("assets/tokens.json")
def case_live_stylesheet_surface_is_not_vacuous() -> None:
    """Non-vacuity for the surface this change added, against what ships.

    A glob that stopped matching, or a comment stripper that ate the file,
    would leave the stylesheet unchecked while the PASS line still read PASS.
    """
    tokens = json.loads((REPO_ROOT / "assets" / "tokens.json").read_text(encoding="utf-8"))
    globs = [
        spec.get("glob")
        for spec in tokens["color"]["declared_hex_surfaces"]["surfaces"]
        if spec.get("kind") == "css_hex"
    ]
    check("a css_hex surface is declared", bool(globs), str(globs))
    matched = [path for glob in globs if glob for path in REPO_ROOT.glob(glob)]
    check("the css_hex glob matches a shipped stylesheet", bool(matched), str(globs))
    found = {
        kit.normalise_hex(raw)
        for path in matched
        for raw in kit.css_hexes(path.read_text(encoding="utf-8"))
    }
    check(
        "the stylesheet scanner returns colours",
        bool(found),
        f"{[p.name for p in matched]} yielded no hex; the scanner has gone blind",
    )
    declared = kit.declared_hexes(tokens.get("color"), set())
    check(
        "every colour the stylesheet ships is declared",
        found <= declared,
        f"undeclared: {sorted(found - declared)}",
    )


# --------------------------------------------------------------------------
# Raster icons (#448). The fixtures are PNGs built here by an encoder written
# independently of the checker's decoder, so the two agree only if both follow
# the PNG specification. Rows cycle through all five filter types, because the
# decoder undoes each one and a mistake in one filter would misread a colour.
# --------------------------------------------------------------------------
INK = (0x1E, 0x20, 0x20)
GROUND = (0xF2, 0xF4, 0xEF)
RETIRED_INK = (0x1F, 0x23, 0x28)


def _png_chunk(kind: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)


def _filter_row(kind: int, row: bytes, previous: bytes, bpp: int) -> bytes:
    out = bytearray()
    for i, value in enumerate(row):
        left = row[i - bpp] if i >= bpp else 0
        up = previous[i]
        up_left = previous[i - bpp] if i >= bpp else 0
        estimate = left + up - up_left
        pa, pb, pc = abs(estimate - left), abs(estimate - up), abs(estimate - up_left)
        paeth = left if pa <= pb and pa <= pc else (up if pb <= pc else up_left)
        predictor = (0, left, up, (left + up) // 2, paeth)[kind]
        out.append((value - predictor) & 0xFF)
    return bytes(out)


def encode_png(pixels: list[list[tuple[int, ...]]], depth: int = 8) -> bytes:
    """An RGB or RGBA PNG; the tuple length of the first pixel picks which."""
    channels = len(pixels[0][0])
    colour_type = {3: 2, 4: 6}[channels]
    height, width = len(pixels), len(pixels[0])
    raw = bytearray()
    previous = bytes(width * channels)
    for y, line in enumerate(pixels):
        row = bytes(value for pixel in line for value in pixel)
        kind = y % 5
        raw.append(kind)
        raw.extend(_filter_row(kind, row, previous, channels))
        previous = row
    header = struct.pack(">IIBBBBB", width, height, depth, colour_type, 0, 0, 0)
    return (
        kit.PNG_SIGNATURE
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw)))
        + _png_chunk(b"IEND", b"")
    )


def _blend(first: tuple[int, ...], second: tuple[int, ...], weight: float) -> tuple[int, ...]:
    return tuple(round(a + (b - a) * weight) for a, b in zip(first, second))


def _icon(*colours: tuple[int, ...], size: int = 10) -> bytes:
    """A square icon of GROUND with the given colours along its first row."""
    pixels = [[GROUND] * size for _ in range(size)]
    for x, colour in enumerate(colours):
        pixels[0][x] = colour
    return encode_png(pixels)


def _tokens_with_raster_surface(**overrides: Any) -> dict[str, Any]:
    tokens = baseline_tokens()
    tokens["color"]["structural_light"] = {
        "ink": {"value": "#1E2020"},
        "bg": {"value": "#F2F4EF"},
    }
    spec = {
        "kind": "raster_icon",
        "glob": "site/icon.png",
        "colors": ["#1E2020", "#F2F4EF"],
        "tolerance": 3,
    }
    spec.update(overrides)
    tokens["color"]["declared_hex_surfaces"]["surfaces"].append(spec)
    return tokens


def _tree_with_icon(tmp: Path, blob: bytes, **overrides: Any) -> Path:
    root = baseline_tree(tmp, tokens=_tokens_with_raster_surface(**overrides))
    site = root / "site"
    site.mkdir(parents=True, exist_ok=True)
    (site / "icon.png").write_bytes(blob)
    stage(root)
    return root


def case_raster_icon_in_palette_passes(tmp: Path) -> None:
    """Ink, ground, and the blends anti-aliasing makes between them all pass."""
    icon = _icon(INK, _blend(INK, GROUND, 0.45), _blend(INK, GROUND, 0.9), INK)
    expect_pass("a raster icon of ink, ground and their blends passes", _tree_with_icon(tmp, icon))


def case_raster_icon_retired_ink_rejected(tmp: Path) -> None:
    """The defect #448 found: the retired ink, 8 from the current one in blue."""
    expect_one_breach(
        "a raster icon drawn in the retired ink rejected",
        _tree_with_icon(tmp, _icon(RETIRED_INK, RETIRED_INK)),
        "site/icon.png: 2 of 100 opaque pixels",
        "#1f2328 x2",
    )


def case_raster_icon_retired_ground_rejected(tmp: Path) -> None:
    """A white ground lies off the ink-to-ground blend line."""
    pixels = [[(255, 255, 255)] * 4 for _ in range(4)]
    expect_one_breach(
        "a raster icon on a retired white ground rejected",
        _tree_with_icon(tmp, encode_png(pixels)),
        "site/icon.png: 16 of 16 opaque pixels",
        "#ffffff x16",
    )


def case_raster_icon_tolerance_is_the_boundary(tmp: Path) -> None:
    """3 off in one channel passes at tolerance 3; 4 off is refused.

    The shift is DOWN in red, away from the ground, so the nearest blend is the
    ink itself. A shift up in every channel would move along the blend line
    toward the ground and stay inside it.
    """
    near = (INK[0] - 3, INK[1], INK[2])
    far = (INK[0] - 4, INK[1], INK[2])
    expect_pass("a pixel at the tolerance passes", _tree_with_icon(tmp / "a", _icon(near)))
    expect_one_breach(
        "a pixel one step past the tolerance rejected",
        _tree_with_icon(tmp / "b", _icon(far)),
        "1 of 100 opaque pixels",
    )


def case_raster_icon_faint_pixel_not_read(tmp: Path) -> None:
    """Below alpha 128 the stored colour is rounding, so it is not read."""
    pixels = [[INK + (255,)] * 4 for _ in range(4)]
    pixels[0][0] = (255, 0, 0, 127)
    expect_pass("a pixel below alpha 128 is not read", _tree_with_icon(tmp / "a", encode_png(pixels)))
    pixels[0][0] = (255, 0, 0, 128)
    expect_one_breach(
        "the same pixel at alpha 128 is read and rejected",
        _tree_with_icon(tmp / "b", encode_png(pixels)),
        "#ff0000 x1",
    )


def case_raster_icon_with_nothing_opaque_refused(tmp: Path) -> None:
    pixels = [[INK + (0,)] * 4 for _ in range(4)]
    expect_refusal(
        "a raster icon with no opaque pixel refused",
        _tree_with_icon(tmp, encode_png(pixels)),
        "has no pixel at alpha 128 or more",
    )


def case_raster_icon_undeclared_colour_refused(tmp: Path) -> None:
    """A listed colour must be a token value, or the list widens the palette."""
    expect_refusal(
        "a raster_icon colour the token file does not declare refused",
        _tree_with_icon(tmp, _icon(INK), colors=["#1E2020", "#FFFFFF"]),
        "does not declare as a token value",
    )


def case_raster_icon_bad_tolerance_refused(tmp: Path) -> None:
    for value in (17, -1, "3", True):
        expect_refusal(
            f"raster_icon tolerance {value!r} refused",
            _tree_with_icon(tmp / str(value), _icon(INK), tolerance=value),
            "states tolerance",
        )


def case_raster_icon_unsupported_png_refused(tmp: Path) -> None:
    """A PNG outside the decoded subset is refused by name, not misread."""
    blob = bytearray(_icon(INK))
    blob[24] = 16  # IHDR bit depth; the CRC is not checked
    expect_refusal(
        "a 16-bit PNG refused rather than misread",
        _tree_with_icon(tmp / "a", bytes(blob)),
        "bit depth 16",
    )
    expect_refusal(
        "a file that is not a PNG refused",
        _tree_with_icon(tmp / "b", b"GIF89a"),
        "is not a PNG file",
    )
    expect_refusal(
        "a PNG cut off before its image data refused",
        _tree_with_icon(tmp / "c", _icon(INK)[:33]),
        "has no readable IHDR or IDAT chunk",
    )
    whole = _icon(INK)
    header_end = len(kit.PNG_SIGNATURE) + 25
    short = encode_png([[INK] * 10 for _ in range(9)])[header_end:]
    expect_refusal(
        "a PNG whose image data is the wrong size refused",
        _tree_with_icon(tmp / "d", whole[:header_end] + short),
        "wrong size or an unknown row filter",
    )


def case_png_decoder_reads_every_filter() -> None:
    """Exact counts through all five filters, RGB and RGBA."""
    rows = [[_blend(INK, GROUND, (x + y) / 12) for x in range(7)] for y in range(6)]
    expected: dict[tuple[int, ...], int] = {}
    for line in rows:
        for pixel in line:
            expected[pixel] = expected.get(pixel, 0) + 1
    got_rgb = dict(kit.png_opaque_colours(encode_png(rows), "rgb"))
    rgba = [[pixel + (200,) for pixel in line] for line in rows]
    got_rgba = dict(kit.png_opaque_colours(encode_png(rgba), "rgba"))
    check("the PNG decoder reads RGB through all five filters", got_rgb == expected, str(got_rgb))
    check("the PNG decoder reads RGBA through all five filters", got_rgba == expected, str(got_rgba))


@needs("assets/tokens.json")
def case_live_raster_icons_are_checked() -> None:
    """Non-vacuity against what ships: both site icons are named and decode."""
    tokens = json.loads((REPO_ROOT / "assets" / "tokens.json").read_text(encoding="utf-8"))
    globs = {
        spec.get("glob")
        for spec in tokens["color"]["declared_hex_surfaces"]["surfaces"]
        if spec.get("kind") == "raster_icon"
    }
    for name in ("site/favicon-32.png", "site/apple-touch-icon.png"):
        matched = any(glob and (REPO_ROOT / name) in REPO_ROOT.glob(glob) for glob in globs)
        check(f"a raster_icon surface covers {name}", matched, str(sorted(globs)))
        opaque = kit.png_opaque_colours((REPO_ROOT / name).read_bytes(), name)
        check(f"{name} has opaque pixels to check", sum(opaque.values()) > 0, str(opaque))


def case_prose_naming_a_hex_declares_nothing(tmp: Path) -> None:
    """The defect the CI poison control found before this suite did.

    assets/tokens.json > color.usage_rules names #3FB950 inside the sentence
    saying that colour belongs to the sibling instrument and must not be used
    here. The first version of `declared_hexes` scanned every string in the
    file, so that sentence read as a declaration and planting the instrument
    green back into a banner PASSED - the ban was its own permission. Only a
    `value` field on a token object declares a colour.
    """
    tokens = baseline_tokens()
    tokens["color"]["usage_rules"] = [
        "The instrument's #3fb950 belongs to skill-harness and is not part of this set."
    ]
    svg = BASELINE_SVG.replace("#e6edf3", "#3fb950")
    expect_one_breach(
        "a hex named in prose is not thereby declared",
        baseline_tree(tmp, tokens=tokens, svg=svg),
        "undeclared hex #3fb950",
    )


def case_declared_hex_is_case_insensitive(tmp: Path) -> None:
    """The kit writes #E6EDF3; the assets write #e6edf3. Both are the colour."""
    expect_pass("a declared hex matches regardless of case", baseline_tree(tmp))


def case_three_digit_hex_normalised(tmp: Path) -> None:
    tokens = baseline_tokens()
    tokens["color"]["structural"]["repo.ink"]["value"] = "#FFFFFF"
    svg = BASELINE_SVG.replace("#e6edf3", "#fff")
    expect_pass(
        "a three-digit hex is normalised before comparison",
        baseline_tree(tmp, tokens=tokens, svg=svg),
    )


def case_alpha_hex_of_declared_colour_passes(tmp: Path) -> None:
    """An eight-digit export of a declared colour matches its token.

    Inkscape and CSS Color 4 emit #rrggbbaa. Cross-review reproduced the
    misleading refusal: the alpha form of an already-declared colour was
    reported as an undeclared colour, telling the maintainer to declare an
    alpha variant of a token the kit already has. The alpha is dropped in
    normalisation instead.
    """
    svg = BASELINE_SVG.replace("#e6edf3", "#e6edf3ff")
    expect_pass(
        "an alpha-carrying hex of a declared colour passes",
        baseline_tree(tmp, svg=svg),
    )


def case_hex_in_a_comment_ignored(tmp: Path) -> None:
    """A comment renders nothing, and both shipped banners name the removed green."""
    svg = BASELINE_SVG.replace(
        "<text", "<!-- was #3fb950, the instrument's colour, removed -->\n  <text"
    )
    expect_pass("a hex inside an XML comment is not scanned", baseline_tree(tmp, svg=svg))


def case_style_block_hex_scanned(tmp: Path) -> None:
    """A colour set in a <style> block ships exactly like an attribute does."""
    svg = BASELINE_SVG.replace(
        "<text", "<style>.seal { stroke: #d29922; }</style>\n  <text"
    )
    expect_one_breach(
        "a hex in a style block is scanned",
        baseline_tree(tmp, svg=svg),
        "undeclared hex #d29922",
    )


# --------------------------------------------------------------------------
# The landing page as a copy surface. Until this check, site/index.html was in
# no surface list, so it said Pi was "the runtime this work targets first" for
# three days after the #547 ruling forbade that on a public surface, and the
# README fix (#561) could not see it.
# --------------------------------------------------------------------------
def _tree_with_site(tmp: Path, html: str = BASELINE_SITE) -> Path:
    tokens = baseline_tokens()
    tokens["copy"]["words_to_avoid_surfaces"]["surfaces"].append(
        {"kind": "html_text", "glob": "site/index.html"}
    )
    tokens["public_claims"]["surfaces"].append({"kind": "html_text", "glob": "site/index.html"})
    root = baseline_tree(tmp, tokens=tokens)
    (root / "site").mkdir()
    (root / "site" / "index.html").write_text(html, encoding="utf-8")
    stage(root)
    return root


def case_site_baseline_passes(tmp: Path) -> None:
    expect_pass("a landing page with no banned copy passes", _tree_with_site(tmp))


def case_site_body_text_banned_word_rejected(tmp: Path) -> None:
    html = BASELINE_SITE.replace("states what it cost", "is robust")
    expect_one_breach(
        "a banned word in landing page text is rejected",
        _tree_with_site(tmp, html),
        "site/index.html:html-text",
        "banned word 'robust'",
    )


def case_site_attribute_copy_rejected(tmp: Path) -> None:
    """alt and meta content are read aloud or shown in a link preview."""
    html = BASELINE_SITE.replace('alt="the receipt glyph"', 'alt="a curated glyph"')
    expect_one_breach(
        "a banned word in an alt attribute is rejected",
        _tree_with_site(tmp, html),
        "banned word 'curated'",
    )
    html = BASELINE_SITE.replace("Records of agent failures.", "Robust records.")
    with tempfile.TemporaryDirectory() as second:
        expect_one_breach(
            "a banned word in a meta description is rejected",
            _tree_with_site(Path(second), html),
            "banned word 'robust'",
        )


def case_site_comment_style_and_script_not_scanned(tmp: Path) -> None:
    """None of the three renders as copy. The page's licence comment is the live case."""
    html = (
        BASELINE_SITE.replace("a comment is not copy", "a robust comment")
        .replace("color: inherit;", "content: 'robust';")
        .replace("</body>", "<script>var unlock = 1;</script></body>")
    )
    expect_pass("comments, style and script on the page are not copy", _tree_with_site(tmp, html))


def case_site_with_no_text_refused(tmp: Path) -> None:
    expect_refusal(
        "a landing page surface that yields no copy is refused",
        _tree_with_site(tmp, "<!DOCTYPE html><html><body></body></html>\n"),
        "HTML scanner saw no copy",
    )


# --------------------------------------------------------------------------
# public_claims: wording the claims ledger forbids on a public surface.
# --------------------------------------------------------------------------
def case_public_claim_on_the_site_rejected(tmp: Path) -> None:
    """The defect this block exists for, as it shipped."""
    html = BASELINE_SITE.replace(
        "<p>Every card states what it cost.</p>",
        "<p>Pi is the runtime this work targets first. There is no tested Pi install yet.</p>",
    )
    expect_one_breach(
        "the shipped Pi-first sentence on the landing page is rejected",
        _tree_with_site(tmp, html),
        "site/index.html:html-text",
        "claims-ledger.md C2",
    )


def case_public_claim_in_readme_rejected(tmp: Path) -> None:
    readme = BASELINE_README + "\nPi is the primary runtime for this work.\n"
    expect_one_breach(
        "a forbidden claim in README prose is rejected",
        baseline_tree(tmp, readme=readme),
        "README.md:prose",
        "claims-ledger.md C2",
    )


def case_public_claim_allowed_wording_passes(tmp: Path) -> None:
    """The ledger's own allowed wording for C2 and C3 must stay sayable."""
    readme = (
        BASELINE_README
        + "\nThe install below is for Claude Code. An install for Pi, another coding "
        "agent, is planned and untested. There is no tested Pi install yet.\n"
    )
    expect_pass("the ledger's allowed Pi wording passes", baseline_tree(tmp, readme=readme))


def case_public_claims_off_a_public_surface_not_scanned(tmp: Path) -> None:
    """Internal records may say Pi-first (ledger C2). Only public surfaces are read."""
    root = baseline_tree(tmp)
    (root / "PRODUCT.md").write_text("Pi is the primary runtime direction.\n", encoding="utf-8")
    stage(root)
    expect_pass("an internal record may state the direction", root)


def case_public_claim_lifted_by_its_receipt(tmp: Path) -> None:
    """Once the missing fact exists, the wording is true and is no longer refused."""
    readme = BASELINE_README + "\nPi is the primary runtime for this work.\n"
    root = baseline_tree(tmp, readme=readme)
    receipts = root / "docs" / "product" / "receipts"
    receipts.mkdir(parents=True)
    (receipts / "2027-01-01-pi-install.md").write_text("A clean Pi install.\n", encoding="utf-8")
    stage(root)
    result = run_checker(root)
    check(
        "a committed Pi install receipt lifts the C2 pattern and says so",
        result.returncode == 0
        and "public claim C2 is lifted by docs/product/receipts/2027-01-01-pi-install.md"
        in result.stdout,
        f"rc={result.returncode} out={result.stdout!r} err={result.stderr!r}",
    )


def case_public_claim_pattern_without_receipt_refused(tmp: Path) -> None:
    tokens = baseline_tokens()
    del tokens["public_claims"]["patterns"][0]["lifted_by_receipt"]
    expect_refusal(
        "a claim pattern that names no lifting receipt is refused",
        baseline_tree(tmp, tokens=tokens),
        "names no lifted_by_receipt glob",
    )


def case_public_claims_block_missing_refused(tmp: Path) -> None:
    tokens = baseline_tokens()
    del tokens["public_claims"]
    expect_refusal(
        "a token file with no public_claims block is refused",
        baseline_tree(tmp, tokens=tokens),
        "public_claims",
    )


def case_public_claims_empty_patterns_refused(tmp: Path) -> None:
    tokens = baseline_tokens()
    tokens["public_claims"]["patterns"] = []
    expect_refusal(
        "an empty public_claims pattern list is refused",
        baseline_tree(tmp, tokens=tokens),
        "public_claims.patterns is empty",
    )


def case_public_claim_pattern_missing_its_example_refused(tmp: Path) -> None:
    """A pattern that stopped matching its own forbidden example checks nothing."""
    tokens = baseline_tokens()
    tokens["public_claims"]["patterns"][0]["regex"] = r"\bPi\b[^.\n]{0,80}\bprimary\b"
    expect_refusal(
        "a pattern that misses its own must_match example is refused",
        baseline_tree(tmp, tokens=tokens),
        "does not match its own must_match example",
    )


def case_public_claim_pattern_hitting_allowed_wording_refused(tmp: Path) -> None:
    tokens = baseline_tokens()
    tokens["public_claims"]["patterns"][0]["regex"] = r"\bPi\b"
    expect_refusal(
        "a pattern that matches its own must_not_match example is refused",
        baseline_tree(tmp, tokens=tokens),
        "matches its own must_not_match example",
    )


def case_public_claim_pattern_without_examples_refused(tmp: Path) -> None:
    tokens = baseline_tokens()
    del tokens["public_claims"]["patterns"][0]["must_match"]
    expect_refusal(
        "a pattern with no must_match example is refused",
        baseline_tree(tmp, tokens=tokens),
        "must_match",
    )


def case_public_claim_bad_regex_refused(tmp: Path) -> None:
    tokens = baseline_tokens()
    tokens["public_claims"]["patterns"][0]["regex"] = r"\bPi(\b"
    expect_refusal(
        "a pattern that does not compile is refused",
        baseline_tree(tmp, tokens=tokens),
        "does not compile",
    )


# --------------------------------------------------------------------------
# Non-vacuity refusals: the checker refuses inputs that would make it blind.
# --------------------------------------------------------------------------
def case_empty_ban_list_refused(tmp: Path) -> None:
    tokens = baseline_tokens()
    tokens["copy"]["words_to_avoid"] = []
    expect_refusal(
        "an empty ban list is refused",
        baseline_tree(tmp, tokens=tokens),
        "copy.words_to_avoid is empty",
    )


def case_surface_matching_nothing_refused(tmp: Path) -> None:
    tokens = baseline_tokens()
    tokens["copy"]["words_to_avoid_surfaces"]["surfaces"][1]["glob"] = "NOTHING.md"
    expect_refusal(
        "a surface glob matching no file is refused",
        baseline_tree(tmp, tokens=tokens),
        "matched no tracked file",
    )


def case_unknown_surface_kind_refused(tmp: Path) -> None:
    tokens = baseline_tokens()
    tokens["copy"]["words_to_avoid_surfaces"]["surfaces"][1]["kind"] = "pdf_copy"
    expect_refusal(
        "an unreadable surface kind is refused",
        baseline_tree(tmp, tokens=tokens),
        "is not one of",
    )


def case_svg_with_no_copy_refused(tmp: Path) -> None:
    """The scanner-blindness guard. No aria-label, no text, no title, no desc."""
    svg = '<svg xmlns="http://www.w3.org/2000/svg"><rect fill="#e6edf3"/></svg>\n'
    expect_refusal(
        "an asset set carrying no readable copy is refused",
        baseline_tree(tmp, svg=svg),
        "scanner saw no copy",
    )


def case_missing_token_file_refused(tmp: Path) -> None:
    (tmp / "assets").mkdir()
    expect_refusal("a tree with no token file is refused", tmp, "no token file")


# --------------------------------------------------------------------------
# The live tree.
# --------------------------------------------------------------------------
@needs("assets/tokens.json")
def case_live_tree_passes() -> None:
    expect_pass("the live repository passes", REPO_ROOT)


def case_live_svg_scanner_sees_real_copy() -> None:
    """Non-vacuity against what ships, ported from the sibling's meta-test.

    Two of the three checks guard an ABSENCE. A scanner returning "" would pass
    every one of them and look exactly like a repository in good order. This
    asserts it reads the banner statement out of the real files -- both from an
    aria-label and from a text element.
    """
    banner = (REPO_ROOT / "assets" / "banner-dark.svg").read_text(encoding="utf-8")
    copy = kit.svg_copy(banner)
    # The probe is the banner's OWN last <text> element, read here by an
    # independent regex, not a phrase copied out of the banner wording. Both
    # checks below were pinned to the literal "Claude Code skills" until
    # 2026-09-07; the ruled line was reworded that day and they went red with
    # the scanner unchanged. A non-vacuity check has to survive a rewrite of the
    # copy it reads, or it is testing the wording instead of the scanner.
    # Comments are stripped first. The banner documents its own layout in an
    # XML comment that itself names a `<text` element, and a regex over the raw
    # file captures that prose instead of the rendered line. ElementTree drops
    # comments, so the checker never saw them; this probe has to do the same.
    body = re.sub(r"<!--.*?-->", "", banner, flags=re.DOTALL)
    texts = re.findall(r"<text\b[^>]*>(.*?)</text>", body, flags=re.DOTALL)
    statement = texts[-1].strip() if texts else ""
    check(
        "the live scanner reads the banner statement",
        len(statement) > 20 and statement in copy,
        f"statement {statement!r} not in scanned copy {copy!r}",
    )
    stripped = kit.svg_copy(banner.replace(' aria-label="', ' data-not-a-label="'))
    check(
        "the aria-label is a distinct source of copy",
        statement in copy and copy != stripped and len(stripped) < len(copy),
        f"with label {len(copy)} chars, without {len(stripped)} chars",
    )


def case_live_banners_carry_no_instrument_palette() -> None:
    """tokens.json > color.usage_rules: that palette belongs to skill-harness."""
    for name in ("banner-dark.svg", "banner-light.svg"):
        text = (REPO_ROOT / "assets" / name).read_text(encoding="utf-8")
        shipped = {kit.normalise_hex(found) for found in kit.svg_hexes(text)}
        borrowed = sorted(shipped.intersection(INSTRUMENT_PALETTE))
        check(
            f"{name} carries no instrument palette",
            not borrowed,
            f"found {borrowed}",
        )


@needs("assets/tokens.json")
def case_live_light_neutrals_are_declared() -> None:
    """The gap that blocked the hex check: a light banner with no tokens."""
    tokens = json.loads((REPO_ROOT / "assets" / "tokens.json").read_text(encoding="utf-8"))
    declared = kit.declared_hexes(tokens.get("color", {}).get("structural_light", {}), set())
    light = (REPO_ROOT / "assets" / "banner-light.svg").read_text(encoding="utf-8")
    shipped = {kit.normalise_hex(found) for found in kit.svg_hexes(light)}
    check(
        "every colour the light banner ships is a declared light neutral",
        bool(shipped) and shipped.issubset(declared),
        f"shipped {sorted(shipped)}, declared light {sorted(declared)}",
    )


@needs("assets/tokens.json")
def case_live_published_digest_matches_the_live_list() -> None:
    """The value MrBinnacle/skill-harness#462 vendors against, checked at source."""
    tokens = json.loads((REPO_ROOT / "assets" / "tokens.json").read_text(encoding="utf-8"))
    copy_block = tokens["copy"]
    published = copy_block["words_to_avoid_digest"]["sha256"]
    computed = word_list_digest(copy_block["words_to_avoid"])
    check(
        "the published digest names the shipped word list",
        published == computed,
        f"published {published}, computed {computed}",
    )


@needs("assets/tokens.json")
def case_live_prose_surface_reads_the_whole_tree() -> None:
    """Non-vacuity for the widest surface, against what ships.

    The prose surface resolves to one label per in-scope document. A glob that
    had stopped matching, or an exclude list that had widened, would leave the
    ruling enforced over a handful of files while the PASS line still read PASS.
    """
    tokens = json.loads((REPO_ROOT / "assets" / "tokens.json").read_text(encoding="utf-8"))
    spec = next(
        surface
        for surface in tokens["copy"]["words_to_avoid_surfaces"]["surfaces"]
        if surface["kind"] == "markdown_prose"
    )
    resolved = kit.surface_copy(REPO_ROOT, spec, kit.tracked_paths(REPO_ROOT))
    tracked = subprocess.run(
        ["git", "ls-files", "*.md"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    ).stdout.split()
    in_scope = [
        name
        for name in tracked
        if not name.startswith("_quarantine/") and name != "CHANGELOG.md"
    ]
    check(
        "the prose surface resolves to every in-scope tracked document",
        len(resolved) == len(in_scope) and len(in_scope) > 100,
        f"surface resolved {len(resolved)} document(s), git tracks {len(in_scope)} in scope",
    )
    check(
        "the prose surface excludes the two documents the ruling left out",
        not any(
            label.startswith("_quarantine/") or label.startswith("CHANGELOG.md")
            for label, _ in resolved
        ),
        "an excluded document reached the prose surface",
    )


@needs("assets/tokens.json")
def case_live_notes_grant_no_permission_no_checker_implements() -> None:
    """#265: a note may not grant a permission that no checker enforces.

    `copy.words_to_avoid_notes` used to say `robust` was "Permitted only when the
    failure it resists is named in the same sentence" and `production-ready` was
    "Permitted only with proof attached". Neither checker read the object at all,
    so both words were banned flat. A contributor who read the note and wrote the
    permitted sentence was refused by a build that the documentation said would
    accept it, and then had no way to tell which of the other documented rules
    were real.

    The binding is deterministic: a note whose text reads as a grant is allowed
    only once a checker reads `words_to_avoid_notes` AND names that word. Both
    halves are greppable, so neither side can drift without this failing.

    Keys beginning with `$` are metadata by the convention `words_to_avoid_digest`
    already uses, and are not permissions.
    """
    tokens = json.loads((REPO_ROOT / "assets" / "tokens.json").read_text(encoding="utf-8"))
    notes = tokens["copy"].get("words_to_avoid_notes", {})
    checkers = {
        name: (REPO_ROOT / "scripts" / name).read_text(encoding="utf-8")
        for name in ("validate_brand_kit.py", "validate_vale_style.py")
    }

    granting = sorted(
        word
        for word, text in notes.items()
        if not word.startswith("$") and _reads_as_a_permission(text)
    )
    unenforced = [
        word
        for word in granting
        if not any(
            "words_to_avoid_notes" in source and word in source for source in checkers.values()
        )
    ]
    check(
        "no note grants a permission that no checker implements",
        not unenforced,
        f"{unenforced} read as permissions; no checker reads words_to_avoid_notes and names them",
    )

    # Non-vacuity: the detector must fire on the wording that was actually removed.
    check(
        "the permission detector fires on the removed wording",
        _reads_as_a_permission("Permitted only with proof attached.")
        and _reads_as_a_permission(
            "Permitted only when the failure it resists is named in the same sentence."
        ),
        "the detector would pass any note, including a grant",
    )
    check(
        "the permission detector does not fire on a historical note",
        not _reads_as_a_permission(notes["earn"]),
        "a historical note was misread as a grant",
    )


@needs("assets/tokens.json")
def case_live_site_is_a_claim_surface() -> None:
    """Both blocks read the shipped page, and the scanner sees its real text."""
    tokens = json.loads((REPO_ROOT / "assets" / "tokens.json").read_text(encoding="utf-8"))
    for block, specs in (
        ("words_to_avoid_surfaces", tokens["copy"]["words_to_avoid_surfaces"]["surfaces"]),
        ("public_claims", tokens["public_claims"]["surfaces"]),
    ):
        check(
            f"{block} reads site/index.html as html_text",
            any(
                spec.get("kind") == "html_text" and spec.get("glob") == "site/index.html"
                for spec in specs
            ),
            f"surfaces: {specs}",
        )
    page = (REPO_ROOT / "site" / "index.html").read_text(encoding="utf-8")
    heading = re.search(r"<h1>(.*?)</h1>", page, flags=re.DOTALL)
    copy = kit.html_text(page)
    check(
        "the live HTML scanner reads the page heading",
        heading is not None and heading.group(1).strip() in copy,
        f"heading {heading.group(1) if heading else None!r} not in scanned copy",
    )
    check(
        "the live HTML scanner skips the licence comment",
        "WITHOUT WARRANTY" in page and "WITHOUT WARRANTY" not in copy,
        "the vendored licence comment reached the scanned copy",
    )


@needs(".github/workflows/tests.yml")
def case_workflow_runs_the_checker() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")
    for fragment in (
        "scripts/test_validate_brand_kit.py",
        "scripts/validate_brand_kit.py",
        "control-brand-copy",
        "control-brand-prose",
        "control-brand-hash",
        "control-brand-hex",
    ):
        check(f"tests.yml carries {fragment}", fragment in workflow, str(WORKFLOW))


def main() -> None:
    in_tempdir = (
        case_untracked_markdown_is_not_scanned,
        case_gitignored_markdown_is_not_scanned,
        case_tracked_markdown_is_still_scanned,
        case_selection_refuses_when_the_tracked_set_cannot_be_read,
        case_markdown_prose_with_a_banned_word_rejected,
        case_readme_heading_rejected,
        case_body_prose_is_reported_as_prose_not_as_a_heading,
        case_prose_line_number_is_the_line_number_in_the_file,
        case_fenced_code_is_out_of_both_markdown_surfaces,
        case_setext_heading_rejected,
        case_quarantine_document_excluded,
        case_changelog_excluded,
        case_exclusion_removing_every_file_refused,
        case_stale_word_list_digest_refused,
        case_missing_word_list_digest_refused,
        case_malformed_package_json_refused,
        case_aria_label_only_rejected,
        case_text_element_rejected,
        case_title_and_desc_scanned,
        case_word_split_across_tspans_rejected,
        case_word_containing_a_banned_word_passes,
        case_package_description_rejected,
        case_ban_list_is_data,
        case_matching_pair_passes,
        case_stale_export_rejected,
        case_edited_export_rejected,
        case_missing_pair_half_rejected,
        case_empty_pairs_with_no_reason_refused,
        case_undeclared_hex_rejected,
        case_css_undeclared_hex_rejected,
        case_css_hex_in_a_comment_ignored,
        case_unknown_hex_surface_kind_refused,
        case_hex_surface_matching_nothing_refused,
        case_missing_hex_surface_block_refused,
        case_raster_icon_in_palette_passes,
        case_raster_icon_retired_ink_rejected,
        case_raster_icon_retired_ground_rejected,
        case_raster_icon_tolerance_is_the_boundary,
        case_raster_icon_faint_pixel_not_read,
        case_raster_icon_with_nothing_opaque_refused,
        case_raster_icon_undeclared_colour_refused,
        case_raster_icon_bad_tolerance_refused,
        case_raster_icon_unsupported_png_refused,
        case_prose_naming_a_hex_declares_nothing,
        case_declared_hex_is_case_insensitive,
        case_three_digit_hex_normalised,
        case_alpha_hex_of_declared_colour_passes,
        case_hex_in_a_comment_ignored,
        case_style_block_hex_scanned,
        case_empty_ban_list_refused,
        case_surface_matching_nothing_refused,
        case_unknown_surface_kind_refused,
        case_svg_with_no_copy_refused,
        case_missing_token_file_refused,
        case_site_baseline_passes,
        case_site_body_text_banned_word_rejected,
        case_site_attribute_copy_rejected,
        case_site_comment_style_and_script_not_scanned,
        case_site_with_no_text_refused,
        case_public_claim_on_the_site_rejected,
        case_public_claim_in_readme_rejected,
        case_public_claim_allowed_wording_passes,
        case_public_claims_off_a_public_surface_not_scanned,
        case_public_claims_block_missing_refused,
        case_public_claims_empty_patterns_refused,
        case_public_claim_pattern_missing_its_example_refused,
        case_public_claim_pattern_hitting_allowed_wording_refused,
        case_public_claim_pattern_without_examples_refused,
        case_public_claim_bad_regex_refused,
        case_public_claim_lifted_by_its_receipt,
        case_public_claim_pattern_without_receipt_refused,
    )
    for case in in_tempdir:
        with tempfile.TemporaryDirectory() as tmp:
            case(Path(tmp))

    case_live_tree_passes()
    case_live_published_digest_matches_the_live_list()
    case_live_prose_surface_reads_the_whole_tree()
    case_live_svg_scanner_sees_real_copy()
    case_live_banners_carry_no_instrument_palette()
    case_live_light_neutrals_are_declared()
    case_live_stylesheet_surface_is_not_vacuous()
    case_png_decoder_reads_every_filter()
    case_live_raster_icons_are_checked()
    case_live_site_is_a_claim_surface()
    case_live_notes_grant_no_permission_no_checker_implements()
    case_workflow_runs_the_checker()

    if FAILURES:
        print(f"FAILED: {len(FAILURES)} case(s): " + ", ".join(FAILURES))
        raise SystemExit(1)
    print(
        f"PASS: brand-kit checker verified across {len(in_tempdir)} temporary "
        "tree(s) plus the live tree; every breach case asserts its own message and "
        "an exact breach count, the scope boundary is pinned by the fixture that "
        "was inverted when it moved, both exclusions have a fixture, the published "
        "word-list digest is checked against the shipped list, and the SVG, "
        "prose and stylesheet scanners and the raster icon decoder are proven "
        "non-vacuous against what ships."
    )


if __name__ == "__main__":
    main()
