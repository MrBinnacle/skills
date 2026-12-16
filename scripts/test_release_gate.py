#!/usr/bin/env python3
"""Contract tests for scripts/release_gate.py (ADR 0002, issue #149).

ADR 0002 (docs/adr/0002-a-release-is-a-delivery-event.md) obliges the manifest
to carry a version on each plugin entry, generated from package.json and
asserted equal by a check -- never typed twice. These cases pin that contract.

Every case drives the shipped script as a subprocess against a seeded
temporary tree (--root), never against module internals: the contract is the
exit code and the printed verdict, because those are what CI and a local run
consume. A live-tree case runs the gate over this repository exactly as a
maintainer would, with no arguments.

THE SEEDED TREE PASSES BY CONSTRUCTION
    Each refusal case below is one mutation of `seeded_tree`, so a FAIL line a
    run prints is attributable to the mutation under test. Refusal cases assert
    the message that names the reason, not merely a non-zero exit -- two
    different faults share one exit code, which is the defect the vacuous
    changeset control documented in tests.yml.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from private_files import needs  # noqa: E402

SCRIPT_DIR = Path(__file__).resolve().parent
GATE = SCRIPT_DIR / "release_gate.py"
REPO_ROOT = SCRIPT_DIR.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "tests.yml"

FAILURES: list[str] = []
NOTES: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        print(f"ok   {name}")
    else:
        print(f"FAIL {name}{': ' + detail if detail else ''}")
        FAILURES.append(name)


def note(text: str) -> None:
    """Record something the suite did NOT verify, rather than leave it silent."""
    print(f"note {text}")
    NOTES.append(text)


def run_gate(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(GATE), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def run_gate_with_env(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    """Run the gate under a controlled environment.

    G6 re-asserts the external spec validator, which needs `npx` and a package
    download. The suite refuses to require that (a suite that fails on a plane
    is a suite people stop running): instead it drives G6 down the validator's
    own `npx`-absent fail-closed path, which is deterministic and network-free.
    The env narrows PATH so `git` stays reachable (the validator enumerates
    cards through it) while `npx` does not, and `python` runs through
    sys.executable's absolute path."""
    return subprocess.run(
        [sys.executable, str(GATE), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        env=env,
    )


def git_init(root: Path) -> None:
    """Make a fixture a git tree the spec validator can enumerate with git ls-files."""
    subprocess.run(["git", "init", "-q"], cwd=root, check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(root), "add", "-A"], check=True, capture_output=True
    )


def git_commit(root: Path, message: str = "commit") -> None:
    """Commit the staged tree with a fixed identity, so a fixture has a HEAD
    the release-mode detector can compare against its base ref."""
    env = dict(os.environ)
    env.update(
        {
            "GIT_AUTHOR_NAME": "fixture",
            "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
            "GIT_COMMITTER_NAME": "fixture",
            "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        }
    )
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(root), "commit", "-q", "-m", message],
        check=True,
        capture_output=True,
        env=env,
    )


def git_repo_with_base(
    root: Path,
    base_version: str,
    head_version: str,
    *,
    pending: bool = False,
) -> Path:
    """A git tree with a `main` base ref at `base_version` and HEAD at
    `head_version` on a `candidate` branch.

    The release-mode detector compares HEAD's package.json version against the
    version at ``git merge-base HEAD main`` (the branch point), so a head
    version that differs from the base is auto-detected as a release ref and a
    head version equal to the base is ordinary -- WITHOUT the ``--release``
    flag. A `main` branch is forced at the base commit so the detector's base
    candidate resolves in a fixture that has no `origin` remote.

    When ``pending`` is set, a well-formed changeset naming the workspace
    package is committed at HEAD, so G3's unconsumed-changesets refusal is the
    thing that distinguishes a release ref from an ordinary one over the same
    tree.
    """
    write(root / "package.json", package_json(base_version))
    plant_manifests(root, [base_version])
    write(root / "CHANGELOG.md", changelog_md(base_version))
    git_init(root)
    git_commit(root, "base")
    # `branch -M`, not `branch -f` (#272). `git init` names the first branch from
    # the host's init.defaultBranch. Where that is already `main`, `branch -f main`
    # refuses to force-update the branch that is checked out and exits 128, which
    # killed the whole run with a traceback. Renaming the current branch to `main`
    # gives the same base ref whatever the host calls its default branch.
    subprocess.run(["git", "-C", str(root), "branch", "-M", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "checkout", "-q", "-b", "candidate"], check=True, capture_output=True)
    write(root / "package.json", package_json(head_version))
    plant_manifests(root, [head_version])
    write(root / "CHANGELOG.md", changelog_md(head_version))
    if pending:
        write(root / ".changeset" / "zzz-pending.md", changeset_md(level="minor"))
    git_commit(root, "candidate")
    return root


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def package_json(version: str) -> str:
    return json.dumps({"name": "mrbinnacle-skills", "version": version}, indent=2) + "\n"


def changeset_md(package: str = "mrbinnacle-skills", level: str = "patch") -> str:
    """A changeset file the way changesets writes them."""
    return f'---\n"{package}": {level}\n---\n\nA described change.\n'


def changelog_md(section_version: str, *, dated: bool = True) -> str:
    """A changelog carrying one section, in this repository's shape.

    ``dated=False`` writes the heading without the release date - the
    half-rolled state behind criterion three.
    """
    date = " - 2026-08-10" if dated else ""
    return f"# Changelog\n\nAll notable changes.\n\n## v{section_version}{date}\n\nShipped.\n"


MANIFEST_PATH = Path(".claude-plugin") / "marketplace.json"
PLUGIN_MANIFEST_PATH = Path(".claude-plugin") / "plugin.json"


def plugin_source(index: int) -> str:
    return f"./plugins/fixture-plugin-{index}"


def plant_manifests(root: Path, versions: Sequence[str | None]) -> None:
    """A marketplace shaped like the shipped one, one entry per version given.

    Each entry names a plugin and its source, and the version lives in that
    plugin's own plugin.json, where the loader reads it. ``None`` stamps a
    plugin.json that declares no version at all -- the second direction of
    drift.
    """
    plugins = []
    for i, version in enumerate(versions):
        name = f"fixture-plugin-{i}"
        plugins.append({"name": name, "source": plugin_source(i), "description": "fixture plugin"})
        plugin: dict[str, object] = {"name": name, "description": "fixture plugin"}
        if version is not None:
            plugin["version"] = version
        plugin["skills"] = []
        write(root / plugin_source(i) / PLUGIN_MANIFEST_PATH, json.dumps(plugin, indent=2) + "\n")
    data = {
        "name": "fixture-skills",
        "owner": {"name": "fixture", "url": "https://example.invalid"},
        "metadata": {"description": "fixture"},
        "plugins": plugins,
    }
    write(root / MANIFEST_PATH, json.dumps(data, indent=2) + "\n")


def plugin_manifest(root: Path, index: int) -> Path:
    return root / plugin_source(index) / PLUGIN_MANIFEST_PATH


def seeded_tree(
    root: Path, *, package: str = "1.2.0", versions: Sequence[str | None] | None = None
) -> Path:
    """The conforming baseline: every declared version equals the package's,
    and the changelog carries a dated section for that version."""
    write(root / "package.json", package_json(package))
    plant_manifests(root, [package] if versions is None else versions)
    write(root / "CHANGELOG.md", changelog_md(package))
    return root


# ----------------------------------------------------------------- G1 lockstep


def case_lockstep_passes() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        result = run_gate("--root", str(root))
        check(
            "a tree whose manifest versions equal the package version passes",
            result.returncode == 0,
            result.stdout + result.stderr,
        )
        check(
            "the pass line names the verdict and the derived version",
            "RELEASE GATE: PASS" in result.stdout and "1.2.0" in result.stdout,
            result.stdout,
        )


def case_declared_but_different_version_is_refused() -> None:
    """Direction one: an entry declares a value, and it is not the package's."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp), versions=["9.9.9"])
        result = run_gate("--root", str(root))
        check(
            "a manifest version other than the package version is refused",
            result.returncode != 0,
            result.stdout,
        )
        check(
            "the refusal names the lockstep failure specifically",
            "version drift" in result.stdout,
            result.stdout,
        )
        check(
            "the refusal names both values and the offending plugin",
            "9.9.9" in result.stdout and "1.2.0" in result.stdout and "fixture-plugin-0" in result.stdout,
            result.stdout,
        )
        check(
            "the refusal names the plugin.json that holds the drifted value",
            "plugins/fixture-plugin-0/.claude-plugin/plugin.json" in result.stdout,
            result.stdout,
        )


def case_marketplace_version_is_not_read() -> None:
    """The marketplace entry no longer carries the version. A stale value left
    there must not satisfy G1 while the plugin.json itself has drifted."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp), versions=["9.9.9"])
        data = json.loads((root / MANIFEST_PATH).read_text("utf-8"))
        data["plugins"][0]["version"] = "1.2.0"
        write(root / MANIFEST_PATH, json.dumps(data, indent=2) + "\n")
        result = run_gate("--root", str(root))
        check(
            "a matching marketplace version does not mask a drifted plugin.json",
            result.returncode != 0 and "version drift" in result.stdout,
            result.stdout,
        )


def case_absent_plugin_json_fails_closed() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        plugin_manifest(root, 0).unlink()
        result = run_gate("--root", str(root))
        check(
            "a plugin.json missing under its source is a failure, not a skip",
            result.returncode != 0
            and "plugins/fixture-plugin-0/.claude-plugin/plugin.json could not be read"
            in result.stdout,
            result.stdout,
        )


def case_source_escaping_the_root_fails_closed() -> None:
    """A version read from outside the repository vouches for nothing here."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp) / "repo")
        data = json.loads((root / MANIFEST_PATH).read_text("utf-8"))
        data["plugins"][0]["source"] = "../outside"
        write(root / MANIFEST_PATH, json.dumps(data, indent=2) + "\n")
        write(
            Path(tmp) / "outside" / PLUGIN_MANIFEST_PATH,
            json.dumps({"name": "fixture-plugin-0", "version": "1.2.0"}) + "\n",
        )
        result = run_gate("--root", str(root))
        check(
            "a plugin source outside the repository is refused under G1",
            result.returncode != 0
            and "G1:" in result.stdout
            and "escapes the repository root" in result.stdout,
            result.stdout,
        )


def case_missing_declaration_is_refused() -> None:
    """Direction two: an entry declares nothing. Absence is drift too -- the
    pre-#149 manifest failed here while declaring no wrong value anywhere."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp), versions=[None])
        result = run_gate("--root", str(root))
        check(
            "a plugin entry with no version is refused",
            result.returncode != 0,
            result.stdout,
        )
        check(
            "the absence refusal is reported as version drift, not skipped",
            "version drift" in result.stdout and "declares no version" in result.stdout,
            result.stdout,
        )


def case_every_failure_reported_in_one_run() -> None:
    """One drifted value and one absent declaration must BOTH be listed by a
    single run. A first-fail gate hides the second fault until the first is
    fixed, which is how stale surfaces survive several review rounds."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp), versions=["9.9.9", None])
        result = run_gate("--root", str(root))
        check(
            "two independent drifts are refused in one run",
            result.returncode != 0,
            result.stdout,
        )
        check(
            "both failures are listed, not only the first",
            "fixture-plugin-0" in result.stdout and "fixture-plugin-1" in result.stdout,
            result.stdout,
        )
        check(
            "the blocked line counts every failure found",
            "2 stale surface(s)" in result.stdout,
            result.stdout,
        )


# ------------------------------------------------------------- fail-closed G1


def case_absent_package_fails_closed() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        (root / "package.json").unlink()
        result = run_gate("--root", str(root))
        check(
            "an unreadable package.json is a failure, not a skip",
            result.returncode != 0 and "could not be read" in result.stdout,
            result.stdout,
        )


def case_unparseable_package_fails_closed() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        write(root / "package.json", "{not json")
        result = run_gate("--root", str(root))
        check(
            "an unparseable package.json is a failure, not a skip",
            result.returncode != 0 and "not parseable JSON" in result.stdout,
            result.stdout,
        )


def case_versionless_package_fails_closed() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        write(root / "package.json", '{"name": "mrbinnacle-skills"}\n')
        result = run_gate("--root", str(root))
        check(
            "a package.json stating no version is a failure - there is nothing to derive from",
            result.returncode != 0 and "states no version" in result.stdout,
            result.stdout,
        )


def case_absent_manifest_fails_closed() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        (root / MANIFEST_PATH).unlink()
        result = run_gate("--root", str(root))
        check(
            "an unreadable manifest is a failure, not a skip",
            result.returncode != 0 and "could not be read" in result.stdout,
            result.stdout,
        )


def case_unparseable_manifest_fails_closed() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        write(root / MANIFEST_PATH, '{"plugins": [}')
        result = run_gate("--root", str(root))
        check(
            "an unparseable manifest is a failure, not a skip",
            result.returncode != 0 and "not parseable JSON" in result.stdout,
            result.stdout,
        )
        check(
            "an unparseable manifest does not also report zero entries",
            "no plugin entries" not in result.stdout,
            result.stdout,
        )


def case_shape_broken_manifest_fails_closed() -> None:
    """`{"plugins": ["x"]}` parsed fine once and raised AttributeError past the
    handler in validate_conformance.py's O7; this gate refuses the shape instead."""
    for bad, why in (
        ('{"plugins": ["x"]}', "a string where an object belongs"),
        ("[1, 2]", "a top-level array"),
        ("{}", "a missing plugins key"),
    ):
        with tempfile.TemporaryDirectory() as tmp:
            root = seeded_tree(Path(tmp))
            write(root / MANIFEST_PATH, bad)
            result = run_gate("--root", str(root))
            check(
                f"a broken-shaped manifest ({why}) fails closed",
                result.returncode != 0 and "not a readable manifest" in result.stdout,
                result.stdout,
            )


def case_zero_plugins_rejected() -> None:
    """A run that compared against nothing checked nothing. Never a pass."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp), versions=[])
        result = run_gate("--root", str(root))
        check(
            "a manifest with no plugin entries is refused",
            result.returncode != 0 and "no plugin entries" in result.stdout,
            result.stdout,
        )


# ------------------------------------------------------- G2 release plan assembles
#
# The incident: `.changeset/quarantine-starts-shipping.md` declared
# `@mrbinnacle/skills` while the workspace package is `mrbinnacle-skills`, so
# `changeset version` refused to assemble a release plan - and the check written
# for that defect ran `changeset status --since=origin/main`, which examines an
# EMPTY set on main, so CI stayed green from 2026-08-24 over a tree no release
# could be cut from (#144 fixed CI; G2 gives the gate its own unscoped verdict).


def case_out_of_workspace_changeset_is_refused() -> None:
    """The full pending set must assemble into a release plan. One changeset
    naming a package outside the workspace means it never will, wherever the
    file sits relative to whatever ref a scoped comparison names."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        write(
            root / ".changeset" / "zzz-out-of-workspace.md",
            changeset_md(package="@mrbinnacle/skills"),
        )
        result = run_gate("--root", str(root))
        check(
            "a changeset naming a package outside the workspace is refused",
            result.returncode != 0,
            result.stdout,
        )
        check(
            "the refusal names the plan-assembly failure specifically",
            "does not assemble" in result.stdout and "not in the workspace" in result.stdout,
            result.stdout,
        )
        check(
            "the refusal names the file and the offending package",
            "zzz-out-of-workspace.md" in result.stdout and "@mrbinnacle/skills" in result.stdout,
            result.stdout,
        )
        check(
            "the plan failure is the only fault the run finds in this tree",
            "1 stale surface(s)" in result.stdout,
            result.stdout,
        )


def case_malformed_changeset_frontmatter_fails_closed() -> None:
    """A changeset whose header cannot be read is exactly as fatal to the plan
    as one naming a wrong package: changesets itself would refuse it. Fail
    closed - listed, never skipped."""
    for bad, why in (
        ('---\n"@mrbinnacle/skills": patch\n', "frontmatter that never closes"),
        ("prose only, no frontmatter\n", "no frontmatter at all"),
    ):
        with tempfile.TemporaryDirectory() as tmp:
            root = seeded_tree(Path(tmp))
            write(root / ".changeset" / "zzz-broken-header.md", bad)
            result = run_gate("--root", str(root))
            check(
                f"an unreadable changeset ({why}) fails closed",
                result.returncode != 0 and "unreadable frontmatter" in result.stdout,
                result.stdout,
            )


def case_deliberate_empty_changeset_passes_with_malformed_control() -> None:
    """The 8-byte artifact `changeset add --empty` writes must PASS G2.

    #170: spec-conformance demands a changeset for any changed package, and
    the changesets CLI names `changeset add --empty` as the remedy when the
    change ships nothing to installed users. G2 rejected that exact file as
    "unreadable frontmatter", so the pair of gates admitted no legal move: an
    author could only falsify a release with a real patch bump or bypass a
    required check.

    The control is in this same case ON PURPOSE. A tree that passes proves
    nothing on its own -- it passes identically if the changeset file is never
    written, or if G2 stops reading .changeset entirely. The unclosed
    frontmatter written into the SAME directory of the SAME seeded tree must
    still FAIL, which is what proves the gate read the directory at all. The
    two assertions cannot drift apart because deleting either one leaves the
    other visibly unpaired.
    """
    empty_changeset = "---\n---\n"
    check(
        "the fixture is the artifact `changeset add --empty` writes: 8 bytes",
        len(empty_changeset.encode("utf-8")) == 8,
        f"{len(empty_changeset.encode('utf-8'))} bytes: {empty_changeset!r}",
    )

    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        target = root / ".changeset" / "zzz-deliberate-empty.md"
        write(target, empty_changeset)
        result = run_gate("--root", str(root))
        check(
            "a deliberate empty changeset passes the gate",
            result.returncode == 0,
            result.stdout + result.stderr,
        )
        check(
            "the pass line is the ordinary healthy verdict, not a skip",
            "RELEASE GATE: PASS" in result.stdout,
            result.stdout,
        )
        check(
            "the empty changeset is named nowhere in the output as a fault",
            target.name not in result.stdout,
            result.stdout,
        )

    # CONTROL, same tree shape, same directory: the gate must still read
    # .changeset and still refuse a frontmatter that genuinely breaks
    # `changeset version`. Without this, the pass above is indistinguishable
    # from a gate that stopped looking.
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        write(
            root / ".changeset" / "zzz-deliberate-empty.md",
            '---\n"mrbinnacle-skills": patch\n',
        )
        result = run_gate("--root", str(root))
        check(
            "CONTROL: an unclosed frontmatter in the same slot still fails",
            result.returncode != 0 and "unreadable frontmatter" in result.stdout,
            result.stdout,
        )
        check(
            "CONTROL: the refusal names the closing --- specifically",
            "does not close" in result.stdout,
            result.stdout,
        )


def case_valid_pending_changesets_pass_the_everyday_run() -> None:
    """Pending changesets are the process working between releases: well-formed
    ones naming workspace packages must never turn an ordinary run red."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        write(root / ".changeset" / "a-good-one.md", changeset_md(level="minor"))
        write(root / ".changeset" / "b-good-two.md", changeset_md())
        result = run_gate("--root", str(root))
        check(
            "well-formed pending changesets pass the ordinary run",
            result.returncode == 0 and "RELEASE GATE: PASS" in result.stdout,
            result.stdout,
        )


# ------------------------------------------------- G3 unconsumed at release time
#
# The incident: dozens of changesets pend against a changelog whose newest
# entry describes a version nobody ever received. Between releases, pending
# changesets ARE the process working. At release time they are fatal: ADR 0002
# makes the version bump's merge the delivery event, and `changeset version`
# consumes every pending file when it rolls. One left behind means the release
# ships while the plan still holds entries - some change silently misses the
# release it was filed against.


def case_unconsumed_changesets_block_release_mode() -> None:
    """The ordinary run passes a pending changeset through; a declared release
    refuses it. The boundary is the point: mid-cycle accumulation is legal,
    releasing over an unconsumed plan is not."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        write(root / ".changeset" / "zzz-pending.md", changeset_md())
        plain = run_gate("--root", str(root))
        check(
            "the ordinary run passes one well-formed pending changeset",
            plain.returncode == 0 and "RELEASE GATE: PASS" in plain.stdout,
            plain.stdout,
        )
        release = run_gate("--release", "--root", str(root))
        check(
            "--release refuses while an unconsumed changeset remains",
            release.returncode != 0,
            release.stdout,
        )
        check(
            "the refusal names unconsumed changesets specifically",
            "unconsumed changeset" in release.stdout and "zzz-pending.md" in release.stdout,
            release.stdout,
        )


def case_release_mode_counts_every_remaining_changeset() -> None:
    """One finding, naming every file left: the count is the size of what the
    release would have shipped without."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        write(root / ".changeset" / "a-left-in.md", changeset_md(level="minor"))
        write(root / ".changeset" / "b-left-two.md", changeset_md())
        result = run_gate("--release", "--root", str(root))
        check(
            "--release reports every remaining file under one finding",
            result.returncode != 0
            and "2 unconsumed changeset(s)" in result.stdout
            and "a-left-in.md" in result.stdout
            and "b-left-two.md" in result.stdout,
            result.stdout,
        )
        check(
            "the unconsumed finding is the only fault in this tree",
            "1 stale surface(s)" in result.stdout,
            result.stdout,
        )


def case_release_mode_ignores_the_changeset_readme() -> None:
    """.changeset/README.md ships with every changesets install. It is
    documentation, not a pending change, and must never block a release."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        write(root / ".changeset" / "README.md", "# Changesets\n\nHow to use them.\n")
        result = run_gate("--release", "--root", str(root))
        check(
            "--release passes a tree whose only .changeset markdown is README.md",
            result.returncode == 0 and "RELEASE GATE: PASS" in result.stdout,
            result.stdout,
        )


# --------------------------------------------------- G4 dated changelog section
#
# The incident: a sibling repository tagged a release whose changelog section
# had never been rolled. The tag promised a version's worth of changes; the
# changelog had no entry for it. Here, the version being released is the one
# package.json declares, and its changelog section must exist AND carry a
# date - an undated heading is a section half-rolled.


def case_missing_changelog_section_is_refused() -> None:
    """package.json declares 1.3.0 while the newest rolled entry is 1.2.0:
    the release would ship a version whose entry was never written."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp), package="1.3.0", versions=["1.3.0"])
        write(root / "CHANGELOG.md", changelog_md("1.2.0"))
        result = run_gate("--root", str(root))
        check(
            "a version with no changelog section is refused",
            result.returncode != 0,
            result.stdout,
        )
        check(
            "the refusal names the missing dated section and the version",
            "no dated section for version 1.3.0" in result.stdout,
            result.stdout,
        )
        check(
            "the changelog refusal is the only fault in this tree",
            "1 stale surface(s)" in result.stdout,
            result.stdout,
        )


def case_undated_changelog_section_is_refused() -> None:
    """A section that names the version but carries no date is not a dated
    section: the roll never recorded when the version was delivered."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        write(root / "CHANGELOG.md", changelog_md("1.2.0", dated=False))
        result = run_gate("--root", str(root))
        check(
            "a version heading without a date is refused",
            result.returncode != 0 and "carries no release date" in result.stdout,
            result.stdout,
        )


def case_absent_changelog_fails_closed() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        (root / "CHANGELOG.md").unlink()
        result = run_gate("--root", str(root))
        check(
            "an unreadable CHANGELOG.md is a failure, not a skip",
            result.returncode != 0 and "could not be read" in result.stdout,
            result.stdout,
        )


def case_version_number_inside_a_larger_one_is_not_a_section_match() -> None:
    """1.2.0 must not be satisfied by a `## v11.2.0` heading: the match is
    boundary-checked in both directions."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        write(root / "CHANGELOG.md", changelog_md("11.2.0"))
        result = run_gate("--root", str(root))
        check(
            "a superset version heading does not satisfy the section requirement",
            result.returncode != 0 and "no dated section for version 1.2.0" in result.stdout,
            result.stdout,
        )


# ----------------------------------------------------- #152 re-asserted at release
#
# ADR 0002 makes the version bump's merge the moment a version becomes
# permanent, so the obligations that already hold on every pull request are
# re-asserted at that moment: the manifest and the published tree name the
# same cards (O7), the external specification validator is clean over the
# published tree, and every workflow action is still pinned to a commit SHA.
# Each is a --release check (it answers "may this version ship", not "are the
# surfaces healthy today") and each ships its own poison control in CI below.
#
# These cases build a tree that CARRIES a published `skills/` tree, because the
# seeded_tree helper above has none. A seeded tree with no skills is the state
# the lockstep/changeset/changelog cases above rely on to stay single-reason,
# so the new checks must skip cleanly when there is nothing published to
# re-assert - and they do, which is itself pinned by a case below.

SKILLS_BUCKET = "engineering"


def skill_card(root: Path, name: str, *, description: str = "fixture card") -> Path:
    """A minimal published card: a SKILL.md two levels under skills/."""
    folder = root / "skills" / SKILLS_BUCKET / name
    write(folder / "SKILL.md", f"---\nname: {name}\ndescription: {description}\n---\n\n# {name}\n")
    return folder


def manifest_with_skills(root: Path, cards: tuple[str, ...], version: str = "1.2.0") -> None:
    """One plugin rooted at the bucket, naming exactly the given cards, in lockstep."""
    source = f"./skills/{SKILLS_BUCKET}"
    write(
        root / MANIFEST_PATH,
        json.dumps(
            {
                "name": "fixture-skills",
                "owner": {"name": "fixture", "url": "https://example.invalid"},
                "plugins": [
                    {"name": "fixture-engineering", "source": source, "description": "fixture"}
                ],
            },
            indent=2,
        )
        + "\n",
    )
    write(
        root / source / PLUGIN_MANIFEST_PATH,
        json.dumps(
            {
                "name": "fixture-engineering",
                "version": version,
                "skills": [f"./{c}" for c in cards],
            },
            indent=2,
        )
        + "\n",
    )


def release_tree_with_skills(root: Path, cards: tuple[str, ...], package: str = "1.2.0") -> Path:
    """A tree releasable except for whatever the case plants: package in
    lockstep with a manifest naming every card, a dated changelog, no pending
    changesets, no workflows."""
    write(root / "package.json", package_json(package))
    manifest_with_skills(root, cards, version=package)
    write(root / "CHANGELOG.md", changelog_md(package))
    for name in cards:
        skill_card(root, name)
    return root


# ----------------------------------------------------- G5 manifest and tree agree


def case_manifest_and_tree_agree_passes_release() -> None:
    """A release tree whose manifest names every published card passes G5."""
    with tempfile.TemporaryDirectory() as tmp:
        root = release_tree_with_skills(Path(tmp), ("alpha-card", "beta-card"))
        result = run_gate("--release", "--root", str(root))
        check(
            "a release tree whose manifest covers the tree passes",
            result.returncode == 0 and "RELEASE GATE: PASS" in result.stdout,
            result.stdout,
        )


def case_manifest_naming_a_missing_card_is_refused_at_release() -> None:
    """Direction one: the manifest points at a path with no card at it. O7 was
    forward-only once and an undercount stayed green; both directions are
    required, and this is the direction a forward-only check still passes."""
    with tempfile.TemporaryDirectory() as tmp:
        root = release_tree_with_skills(Path(tmp), ("alpha-card",))
        # name a ghost card the tree does not publish
        manifest_with_skills(root, ("alpha-card", "ghost-card"))
        result = run_gate("--release", "--root", str(root))
        check(
            "a manifest naming a path with no card is refused at release",
            result.returncode != 0,
            result.stdout,
        )
        check(
            "the refusal names the manifest/tree disagreement",
            "G5:" in result.stdout and "no card at the path" in result.stdout,
            result.stdout,
        )
        check(
            "the refusal names the ghost card",
            "ghost-card" in result.stdout,
            result.stdout,
        )
        check(
            "the manifest/tree refusal is the only fault in this tree",
            "1 stale surface(s)" in result.stdout,
            result.stdout,
        )


def case_unexposed_card_is_refused_at_release() -> None:
    """Direction two: a published card no plugin names. The forward-only
    check stays green here, which is the whole reason this direction exists."""
    with tempfile.TemporaryDirectory() as tmp:
        root = release_tree_with_skills(Path(tmp), ("alpha-card", "beta-card"))
        # drop beta-card from the manifest while leaving it published
        manifest_with_skills(root, ("alpha-card",))
        result = run_gate("--release", "--root", str(root))
        check(
            "a published card named by no plugin is refused at release",
            result.returncode != 0,
            result.stdout,
        )
        check(
            "the refusal names the unexposed card",
            "G5:" in result.stdout
            and "named by no plugin" in result.stdout
            and "beta-card" in result.stdout,
            result.stdout,
        )
        check(
            "the unexposed-card refusal is the only fault in this tree",
            "1 stale surface(s)" in result.stdout,
            result.stdout,
        )


def case_g5_skips_when_nothing_is_published() -> None:
    """A seeded tree (no skills/, empty skills arrays) must not turn red on G5:
    O7's vacuum ("checked nothing") is the fixture state, not a disagreement.
    This is what keeps the lockstep/changeset/changelog cases single-reason."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        result = run_gate("--release", "--root", str(root))
        check(
            "a tree with no skills/ does not fail on the manifest/tree check",
            "G5:" not in result.stdout,
            result.stdout,
        )


def case_manifest_naming_cards_with_no_skills_dir_is_refused() -> None:
    """A missing skills/ directory is not a skip when the manifest still names
    cards. Gating the skip on directory presence left that disagreement green
    (the manifest claims cards; the tree is gone) while claiming the surfaces
    agree. O7 itself refuses the dangling paths; G5 must surface that refusal.
    """
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        # no skills/ directory, but the manifest names a card that is not there
        manifest_with_skills(root, ("ghost-card",))
        result = run_gate("--release", "--root", str(root))
        check(
            "a missing skills/ dir with a manifest that names cards is refused",
            result.returncode != 0,
            result.stdout,
        )
        check(
            "the refusal is the dangling-path disagreement, not a vacuum skip",
            "G5:" in result.stdout
            and "no card at the path" in result.stdout
            and "ghost-card" in result.stdout,
            result.stdout,
        )
        check(
            "the missing-tree disagreement is the only fault in this tree",
            "1 stale surface(s)" in result.stdout,
            result.stdout,
        )


def case_live_manifest_and_tree_agree() -> None:
    """The live assertion: the shipped manifest covers the live published
    tree, both directions. The conformance suite pins O7 over the live tree
    too; this pins the release gate's re-assertion of it."""
    sys.path.insert(0, str(SCRIPT_DIR))
    import release_gate as gate  # noqa: E402
    import validate_conformance as conformance  # noqa: E402
    result = conformance.check_plugin_manifest(REPO_ROOT)
    check(
        "the live manifest and published tree agree, both directions",
        result.verdict == "PASS",
        f"{result.verdict}: {result.detail}",
    )
    errors: list[str] = []
    gate.gate_manifest_tree_agreement(REPO_ROOT, errors)
    check(
        "the release gate's G5 re-assertion passes over the live tree",
        not errors,
        str(errors),
    )


# ----------------------------------------------------- G6 external spec validator


# A PATH that keeps `git` (the validator enumerates cards through it) and drops
# `npx`, so the external spec validator takes its own network-free fail-closed
# path instead of the suite needing a package download. `python` runs through
# sys.executable's absolute path, so it does not need to be on PATH here.
NO_NPX_PATH = "/usr/bin:/bin"


def no_npx_env() -> dict[str, str] | None:
    """An environment in which `git` resolves and `npx` does not, or None when
    this host cannot provide one (#272).

    On POSIX the fixed `NO_NPX_PATH` does it, as before. On Windows that PATH
    names no directory at all, so `git` was not found either: the gate died with
    a traceback instead of refusing, and three assertions about the refusal's
    text then failed on a host where the gate itself was correct. There the PATH
    is the one directory `git` lives in, plus SYSTEMROOT, which a Windows child
    process needs to start.

    None means `npx` sits in the same directory as `git`, so no PATH can keep
    one and drop the other. The caller skips by name; it never passes silently.
    """
    env = {"PYTHONUTF8": "1"}
    if os.name != "nt":
        env["PATH"] = NO_NPX_PATH
        return env
    git = shutil.which("git")
    if git is None:
        return None
    git_dir = str(Path(git).parent)
    if shutil.which("npx", path=git_dir) is not None:
        return None
    env["PATH"] = git_dir
    for name in ("SYSTEMROOT", "SystemRoot"):
        if name in os.environ:
            env[name] = os.environ[name]
    return env


def case_g6_reds_when_the_spec_validator_cannot_run() -> None:
    """G6 wraps the external spec validator as a subprocess and reports its
    verdict. Driven down the validator's own `npx`-absent path so the suite needs
    no network: the validator refuses to run without npx, and G6 must refuse the
    release on that refusal -- a release the external validator never verified
    is not a release the gate may pass. The tree is a git tree with a published
    card and a manifest in lockstep, so G1/G5 are silent and G6 is the only
    finding."""
    env = no_npx_env()
    if env is None:
        note(
            "G6 refusal path not run -- this host has no PATH that keeps `git` "
            "and drops `npx` (git is absent, or npx sits in git's directory). "
            "Four checks skipped: the release is refused, the refusal is under "
            "G6, it carries the validator's reason, and it is the only fault."
        )
        return
    with tempfile.TemporaryDirectory() as tmp:
        root = release_tree_with_skills(Path(tmp), ("alpha-card",))
        git_init(root)
        result = run_gate_with_env(
            env,
            "--release",
            "--root",
            str(root),
        )
        # A non-zero exit alone does not show a refusal: a gate that crashed
        # exits non-zero too, and that is what this case used to accept (#272).
        check(
            "a release whose external spec validator could not run is refused",
            result.returncode != 0 and "Traceback" not in result.stderr,
            result.stdout + result.stderr,
        )
        check(
            "the refusal is reported under G6",
            "G6:" in result.stdout
            and "external specification validator" in result.stdout,
            result.stdout,
        )
        check(
            "the refusal carries the validator's own reason (npx absent)",
            "npx" in result.stdout,
            result.stdout,
        )
        check(
            "the spec-validator refusal is the only fault in this tree",
            "1 stale surface(s)" in result.stdout,
            result.stdout,
        )


def case_live_spec_conformance_when_npx_is_reachable() -> None:
    """Criterion 2 against the real artifact: when npx is on PATH, G6 must
    pass over the live published tree. Skipped with a note when npx is absent
    so a plane without node still runs the rest of the suite; CI's release-gate
    job sets up node, so the green path is exercised there via this case.
    """
    import shutil

    if shutil.which("npx") is None:
        note(
            "live G6 green path not run -- npx is not on PATH. "
            "CI's release-gate job sets up node so this case runs there."
        )
        return
    sys.path.insert(0, str(SCRIPT_DIR))
    import release_gate as gate  # noqa: E402
    errors: list[str] = []
    gate.gate_spec_conformance(REPO_ROOT, errors)
    check(
        "the live published tree is clean under the external spec validator",
        not errors,
        str(errors),
    )


# ----------------------------------------------------- G7 workflow actions pinned


def workflow_with_uses(root: Path, *uses_lines: str) -> None:
    """A workflow file whose steps carry the given `uses:` lines verbatim."""
    body = "name: control\non: [push]\njobs:\n  build:\n    runs-on: ubuntu-latest\n    steps:\n"
    for line in uses_lines:
        body += f"      - {line}\n"
    write(root / ".github" / "workflows" / "control.yml", body)


def case_a_pinned_workflow_passes_release() -> None:
    """A workflow whose every `uses:` is pinned to a 40-hex SHA passes G7."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        workflow_with_uses(
            root,
            "uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4",
            "uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065 # v5",
        )
        result = run_gate("--release", "--root", str(root))
        check(
            "a workflow pinned to commit SHAs passes the release gate",
            result.returncode == 0 and "RELEASE GATE: PASS" in result.stdout,
            result.stdout,
        )


def case_a_mutable_workflow_ref_is_refused_at_release() -> None:
    """A floating tag is not a pin (CVE-2025-30066 repointed every
    tj-actions/changed-files tag from v1 to v45 inside 24 hours). G7 must refuse
    it, naming the file, the line, and the mutable ref, and it must be the only
    fault in a tree whose every other surface is clean."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        workflow_with_uses(
            root,
            "uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4",
            "uses: actions/setup-python@v5",
            "uses: actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020 # v4.4.0",
        )
        result = run_gate("--release", "--root", str(root))
        check(
            "a workflow using a mutable ref is refused at release",
            result.returncode != 0,
            result.stdout,
        )
        check(
            "the refusal is reported under G7",
            "G7:" in result.stdout and "mutable ref" in result.stdout,
            result.stdout,
        )
        check(
            "the refusal names the file and the offending line",
            ".github/workflows/control.yml:8" in result.stdout,
            result.stdout,
        )
        check(
            "the refusal names the mutable ref a reader would type",
            "actions/setup-python@v5" in result.stdout,
            result.stdout,
        )
        check(
            "the two pinned lines are not also reported",
            result.stdout.count("G7:") == 1,
            result.stdout,
        )
        check(
            "the mutable-ref refusal is the only fault in this tree",
            "1 stale surface(s)" in result.stdout,
            result.stdout,
        )


def case_an_abbreviated_sha_is_not_a_pin() -> None:
    """A short SHA is still mutable: GitHub Actions requires the full 40 hex,
    and an abbreviated ref is the shape a careless re-pin takes."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        workflow_with_uses(root, "uses: actions/checkout@11d5960a # abbreviated")
        result = run_gate("--release", "--root", str(root))
        check(
            "an abbreviated SHA is refused as a mutable ref",
            result.returncode != 0
            and "G7:" in result.stdout
            and "actions/checkout@11d5960a" in result.stdout,
            result.stdout,
        )


def case_a_local_action_is_not_in_scope() -> None:
    """A `./` action is repo code pinned by the commit, not a third-party
    action pinned by a SHA, so G7 must leave it alone."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        workflow_with_uses(root, "uses: ./.github/actions/local")
        result = run_gate("--release", "--root", str(root))
        check(
            "a local ./ action is not flagged as a mutable ref",
            result.returncode == 0 and "G7:" not in result.stdout,
            result.stdout,
        )


def case_g7_skips_when_no_workflows() -> None:
    """A tree with no workflow directory has nothing to re-pin. This is what
    keeps the seeded-tree lockstep/changeset/changelog cases single-reason."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        result = run_gate("--release", "--root", str(root))
        check(
            "a tree with no workflows does not fail on the pinning check",
            "G7:" not in result.stdout,
            result.stdout,
        )


def case_live_workflow_actions_are_pinned() -> None:
    """The live assertion: every shipped `uses:` is pinned to a full 40-hex SHA.
    This is the acceptance criterion pinned against the real artifact rather
    than only against fixtures built to pass."""
    sys.path.insert(0, str(SCRIPT_DIR))
    import release_gate as gate  # noqa: E402
    errors: list[str] = []
    gate.gate_workflow_pins(REPO_ROOT, errors)
    check(
        "every shipped workflow action is pinned to a full commit SHA",
        not errors,
        str(errors),
    )


# ------------------------------------------------- #153 mode-awareness, G8, G9
#
# The gate becomes a required status check. A gate required on every pull
# request without mode-awareness deadlocks the repository, because the
# release-only checks are false on every ordinary PR that adds a changeset.
# The gate therefore distinguishes a release ref from an ordinary one by
# whether the package.json version CHANGED relative to the merge-base with the
# default branch, and runs the release-only subset solely in release mode.
# The --release flag remains the override a fixture or an explicit run uses.


def case_a_version_bump_is_auto_detected_as_a_release_ref() -> None:
    """Criterion 1: a git tree whose package.json version changed relative to
    its base is a release ref even with no --release flag. The same tree with
    an unchanged version is ordinary. The distinguishing evidence is G3 -- the
    unconsumed-changesets check that runs in release mode only -- over a tree
    that carries a pending changeset either way, which is also criterion 8 at
    the unit level (a check that runs in one mode and not the other)."""
    with tempfile.TemporaryDirectory() as tmp:
        release_root = git_repo_with_base(Path(tmp), "1.2.0", "1.3.0", pending=True)
        release = run_gate("--root", str(release_root))
        check(
            "a version bump is auto-detected as a release ref (no --release)",
            release.returncode != 0,
            release.stdout,
        )
        check(
            "the auto-detected release ref runs G3, the release-only check",
            "unconsumed changeset" in release.stdout,
            release.stdout,
        )
        check(
            "the release-ref refusal is single-reason",
            "1 stale surface(s)" in release.stdout,
            release.stdout,
        )
    with tempfile.TemporaryDirectory() as tmp:
        ordinary_root = git_repo_with_base(Path(tmp), "1.2.0", "1.2.0", pending=True)
        ordinary = run_gate("--root", str(ordinary_root))
        check(
            "a version unchanged relative to the base is ordinary and passes",
            ordinary.returncode == 0 and "RELEASE GATE: PASS" in ordinary.stdout,
            ordinary.stdout,
        )
        check(
            "the ordinary ref does NOT run G3 -- the release-only check is absent",
            "unconsumed changeset" not in ordinary.stdout,
            ordinary.stdout,
        )


def case_an_ordinary_git_ref_with_a_changeset_passes() -> None:
    """Criterion 3: an ordinary pull request that adds a changeset passes the
    gate. This is the deadlock the mode-awareness exists to prevent -- the same
    tree, treated as a release, refuses on G3; treated as ordinary, it passes."""
    with tempfile.TemporaryDirectory() as tmp:
        root = git_repo_with_base(Path(tmp), "1.2.0", "1.2.0", pending=True)
        result = run_gate("--root", str(root))
        check(
            "an ordinary git ref with a pending changeset passes",
            result.returncode == 0 and "RELEASE GATE: PASS" in result.stdout,
            result.stdout,
        )
        check(
            "the ordinary ref leaves the release-only G3 silent",
            "unconsumed changeset" not in result.stdout,
            result.stdout,
        )


def case_a_release_git_ref_with_unconsumed_changesets_fails() -> None:
    """Criterion 4: a release ref (version changed, auto-detected, no --release)
    with unconsumed changesets fails the gate. The release would ship while the
    plan still held entries -- the exact refusal G3 exists to make, now driven
    by mode detection rather than a flag."""
    with tempfile.TemporaryDirectory() as tmp:
        root = git_repo_with_base(Path(tmp), "1.2.0", "1.3.0", pending=True)
        result = run_gate("--root", str(root))
        check(
            "a release git ref with unconsumed changesets fails",
            result.returncode != 0,
            result.stdout,
        )
        check(
            "the refusal is the unconsumed-changesets check (G3)",
            "unconsumed changeset" in result.stdout,
            result.stdout,
        )
        check(
            "the refusal is single-reason",
            "1 stale surface(s)" in result.stdout,
            result.stdout,
        )


def case_release_flag_still_forces_release_mode_on_a_fixture() -> None:
    """The --release flag is the override a fixture (no git, no base ref) uses
    to force release mode. Auto-detection alone returns ordinary for a
    history-less tree, so the flag must keep working or every seeded-tree
    release case goes green for the wrong reason."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        write(root / ".changeset" / "zzz-pending.md", changeset_md())
        plain = run_gate("--root", str(root))
        forced = run_gate("--release", "--root", str(root))
        check(
            "a fixture with no git history is ordinary without the flag",
            plain.returncode == 0 and "RELEASE GATE: PASS" in plain.stdout,
            plain.stdout,
        )
        check(
            "--release still forces release mode on a history-less fixture",
            forced.returncode != 0 and "unconsumed changeset" in forced.stdout,
            forced.stdout,
        )


# ----------------------------------------------------- G8 tag is SemVer normal form
#
# The tag a release cuts is `v<version>`. Release immutability is enabled on
# this repository, so a spent tag name can never be reused -- a malformed tag
# spent at cut time cannot be re-cut later, which is why G8 blocks rather than
# reports. ADR 0002 takes the normal form (X.Y.Z) from the next release onward.


def case_non_semver_normal_form_version_is_refused_at_release() -> None:
    """Criterion 5: a version that is not Semantic Versioning normal form
    produces a tag that is not vX.Y.Z, and the gate refuses it BEFORE the tag
    is cut. Each shape is a distinct way a maintainer mistypes a version, and
    each must refuse under G8 naming the tag and the requirement."""
    for bad in (
        "1.2",          # too few fields
        "1.2.3-beta",   # prerelease suffix
        "1.2.0+build",  # build metadata
        "v1.2.0",       # leading v already in the version
        "1.02.0",       # leading zero
    ):
        with tempfile.TemporaryDirectory() as tmp:
            root = seeded_tree(Path(tmp), package=bad, versions=[bad])
            write(root / "CHANGELOG.md", changelog_md(bad))
            result = run_gate("--release", "--root", str(root))
            check(
                f"a non-SemVer-normal version ({bad!r}) is refused at release",
                result.returncode != 0 and "G8:" in result.stdout,
                result.stdout,
            )
            check(
                f"the G8 refusal names the malformed tag v{bad}",
                f"v{bad}" in result.stdout and "Semantic Versioning normal form" in result.stdout,
                result.stdout,
            )
            check(
                f"the G8 refusal is single-reason for {bad!r}",
                "1 stale surface(s)" in result.stdout,
                result.stdout,
            )


def case_semver_normal_form_version_passes_g8() -> None:
    """A normal-form version (X.Y.Z) passes G8 -- the positive half of the
    contract, against the real normal form ADR 0002 requires."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))  # 1.2.0, normal form
        result = run_gate("--release", "--root", str(root))
        check(
            "a SemVer-normal version passes G8",
            "G8:" not in result.stdout,
            result.stdout,
        )


def case_g8_is_release_only() -> None:
    """G8 is a release-only check: an ordinary ref with a non-normal version
    is not about to cut a tag, so the gate must not refuse it on G8. This is
    what keeps an in-progress bump (version half-typed) from turning every
    ordinary run red."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp), package="1.2", versions=["1.2"])
        write(root / "CHANGELOG.md", changelog_md("1.2"))
        result = run_gate("--root", str(root))
        check(
            "G8 does not fire in ordinary mode over a non-normal version",
            "G8:" not in result.stdout,
            result.stdout,
        )


# ----------------------------------------------------- G9 clean working tree
#
# A release that ships while the worktree carries uncommitted changes delivers
# something other than what the version bump commit recorded, so G9 refuses a
# dirty tree. It skips a tree without a HEAD commit (a fixture with only `git
# init` has no committed state to dirty), which keeps the seeded-tree and G6
# cases single-reason.


def case_dirty_tree_is_refused_at_release() -> None:
    """Criterion 6: a dirty working tree is refused in release mode. The tree
    is a real release ref (version changed, auto-detected) committed clean,
    then dirtied with one uncommitted file -- so G9 is the only fault."""
    with tempfile.TemporaryDirectory() as tmp:
        root = git_repo_with_base(Path(tmp), "1.2.0", "1.3.0")
        write(root / "uncommitted.txt", "a change the version bump did not record\n")
        result = run_gate("--root", str(root))
        check(
            "a dirty working tree is refused in release mode",
            result.returncode != 0 and "G9:" in result.stdout,
            result.stdout,
        )
        check(
            "the G9 refusal names the uncommitted change",
            "uncommitted.txt" in result.stdout,
            result.stdout,
        )
        check(
            "the clean-tree refusal is single-reason",
            "1 stale surface(s)" in result.stdout,
            result.stdout,
        )


def case_clean_release_tree_passes_g9() -> None:
    """The positive half: a clean release ref (committed, version changed)
    passes the gate, and G9 is silent. The whole tree must be releasable, so
    this also pins that auto-detection + G8 + G9 compose cleanly."""
    with tempfile.TemporaryDirectory() as tmp:
        root = git_repo_with_base(Path(tmp), "1.2.0", "1.3.0")
        result = run_gate("--root", str(root))
        check(
            "a clean release ref passes the gate",
            result.returncode == 0 and "RELEASE GATE: PASS" in result.stdout,
            result.stdout,
        )
        check(
            "G9 is silent on a clean tree",
            "G9:" not in result.stdout,
            result.stdout,
        )


def case_g9_skips_a_fixture_with_no_head_commit() -> None:
    """G9 skips a tree that has no HEAD commit -- a fixture with only `git
    init` (the G6 control's shape) has no committed state to dirty. This is
    what keeps the G6 poison control single-reason once G9 lands."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        git_init(root)  # init + add, no commit -> no HEAD
        result = run_gate("--release", "--root", str(root))
        check(
            "G9 skips a git tree with no HEAD commit",
            "G9:" not in result.stdout,
            result.stdout,
        )


# --------------------------------------------------------- compound refusal list


def case_all_three_refusals_land_in_one_run() -> None:
    """One tree, three unmet checks, three listed failures in a single run.
    A first-fail gate would show one and hide the other two until each was
    fixed in turn - three review rounds to learn what this run says at once.
    The manifest is held in lockstep so the count proves the three findings
    are exactly G2, G3 and G4."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp), package="1.3.0", versions=["1.3.0"])
        write(root / "CHANGELOG.md", changelog_md("1.2.0"))
        write(root / ".changeset" / "a-valid.md", changeset_md(level="minor"))
        write(
            root / ".changeset" / "b-misnamed.md",
            changeset_md(package="@mrbinnacle/skills"),
        )
        result = run_gate("--release", "--root", str(root))
        check(
            "a tree failing all three checks is refused",
            result.returncode != 0,
            result.stdout,
        )
        check(
            "the plan-assembly failure is listed",
            "does not assemble" in result.stdout
            and "@mrbinnacle/skills" in result.stdout,
            result.stdout,
        )
        check(
            "the unconsumed-changesets failure is listed",
            "unconsumed changeset(s) remain" in result.stdout,
            result.stdout,
        )
        check(
            "the missing dated section is listed",
            "no dated section for version 1.3.0" in result.stdout,
            result.stdout,
        )
        check(
            "all three failures are counted by the blocked line",
            "3 stale surface(s)" in result.stdout,
            result.stdout,
        )
        check(
            "lockstep stayed silent - the three findings are G2, G3 and G4 alone",
            "version drift" not in result.stdout,
            result.stdout,
        )


# ------------------------------------------------------------------- --write


def case_write_derives_every_entry_from_the_package() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp), versions=["0.0.1", None])
        result = run_gate("--write", "--root", str(root))
        check(
            "--write exits 0 after stamping the seeded tree",
            result.returncode == 0,
            result.stdout + result.stderr,
        )
        declared = {
            i: json.loads(plugin_manifest(root, i).read_text("utf-8")).get("version")
            for i in range(2)
        }
        check(
            "--write derives EVERY entry's version from package.json",
            set(declared.values()) == {"1.2.0"},
            str(declared),
        )
        verify = run_gate("--root", str(tmp))
        check(
            "the written tree verifies in lockstep",
            verify.returncode == 0,
            verify.stdout,
        )


def case_write_is_idempotent() -> None:
    """Generated data must be stable under re-runs; churn would make every
    unrelated commit carry a diff."""
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp), versions=["0.0.1"])
        first = run_gate("--write", "--root", str(root))
        once = plugin_manifest(root, 0).read_bytes()
        second = run_gate("--write", "--root", str(root))
        twice = plugin_manifest(root, 0).read_bytes()
        check(
            "--write is idempotent: a second run writes identical bytes",
            first.returncode == 0 and second.returncode == 0 and once == twice,
            first.stdout + second.stdout,
        )


def case_write_fails_closed_on_unreadable_inputs() -> None:
    victims = (
        (Path("package.json"), "unreadable source"),
        (MANIFEST_PATH, "unreadable marketplace"),
        (Path(plugin_source(1)) / PLUGIN_MANIFEST_PATH, "unreadable target"),
    )
    for victim, why in victims:
        with tempfile.TemporaryDirectory() as tmp:
            root = seeded_tree(Path(tmp), versions=["0.0.1", "0.0.1"])
            (root / victim).unlink()
            result = run_gate("--write", "--root", str(root))
            check(
                f"--write fails closed on an {why}, writing nothing",
                result.returncode != 0 and "RELEASE GATE: PASS" not in result.stdout,
                result.stdout,
            )
            if victim != MANIFEST_PATH:
                check(
                    f"--write stamped no plugin.json when one input was unreadable ({why})",
                    '"version": "0.0.1"' in plugin_manifest(root, 0).read_text("utf-8"),
                    plugin_manifest(root, 0).read_text("utf-8"),
                )


# ------------------------------------------------------------- G12 Pi pin

PI_README = (
    "pi install git:github.com/MrBinnacle/skills{ref}\n\n"
    '`{{"source": "git:github.com/MrBinnacle/skills{ref}", "extensions": []}}`\n'
)


def case_pi_install_pinned_to_the_version_passes() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        write(root / "README.md", PI_README.format(ref="@v1.2.0"))
        result = run_gate("--root", str(root))
        check("G12: a Pi install pinned to v<version> passes", result.returncode == 0, result.stdout)


def case_unpinned_pi_install_is_refused() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        write(root / "README.md", PI_README.format(ref=""))
        result = run_gate("--root", str(root))
        check(
            "G12: a Pi install with no tag is refused in its own words",
            result.returncode == 1 and "G12: Pi install drift" in result.stdout and "no tag" in result.stdout,
            result.stdout,
        )


def case_pi_install_on_an_old_tag_is_refused() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        write(root / "README.md", PI_README.format(ref="@v1.2.0").replace("@v1.2.0", "@v1.1.0", 1))
        result = run_gate("--root", str(root))
        check(
            "G12: one Pi source on an old tag is refused, naming that tag",
            result.returncode == 1 and "names v1.1.0" in result.stdout,
            result.stdout,
        )


def case_stale_settings_form_alone_is_refused() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        stale = PI_README.format(ref="@v1.2.0").replace('skills@v1.2.0"', 'skills"')
        write(root / "README.md", stale)
        result = run_gate("--root", str(root))
        check(
            "G12: the settings.json form alone left untagged is refused",
            result.returncode == 1 and "no tag" in result.stdout,
            result.stdout,
        )


def case_write_pins_every_pi_source() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = seeded_tree(Path(tmp))
        write(root / "README.md", PI_README.format(ref="@v1.1.0").replace("@v1.1.0", "", 1))
        result = run_gate("--root", str(root), "--write")
        text = (root / "README.md").read_text("utf-8")
        check(
            "G12: --write pins every Pi source, tagged or not, then passes",
            result.returncode == 0 and text == PI_README.format(ref="@v1.2.0"),
            result.stdout + text,
        )


def case_live_tree_in_lockstep() -> None:
    """The shipped tree, checked exactly as a maintainer checks it: no
    arguments. This pins the acceptance criterion against the real artifact --
    every live plugin's plugin.json declares a version, derived by --write
    from package.json -- rather than only against fixtures built to pass."""
    result = run_gate()
    check(
        "the live tree passes the gate with no arguments",
        result.returncode == 0 and "RELEASE GATE: PASS" in result.stdout,
        result.stdout + result.stderr,
    )
    package = json.loads((REPO_ROOT / "package.json").read_text(encoding="utf-8"))
    manifest = json.loads((REPO_ROOT / MANIFEST_PATH).read_text(encoding="utf-8"))
    undeclared = [
        p["name"]
        for p in manifest["plugins"]
        if json.loads(
            (REPO_ROOT / p["source"]["path"] / PLUGIN_MANIFEST_PATH).read_text(encoding="utf-8")
        ).get("version")
        != package["version"]
    ]
    check(
        "every live plugin's plugin.json declares the package.json version",
        not undeclared,
        f"entries not at {package['version']}: {undeclared}",
    )


# ------------------------------------------------------------------ CI wiring
#
# The gate's verdict must not depend on where it runs: CI executes the same
# argument-less command a local run does, so neither surface can grow flags or
# context the other lacks. These cases read tests.yml the way the eval-corpus
# suite reads it -- as text, asserting the wiring that exists rather than
# parsing YAML into a different dialect.


def workflow_job(name: str) -> str:
    """One job's body from tests.yml, from its key to the next top-level job."""
    match = re.search(rf"(?ms)^  {re.escape(name)}:\n(.*?)(?=^  \S|\Z)", WORKFLOW.read_text("utf-8"))
    return match.group(1) if match else ""


def named_step(job: str, step_name: str) -> str:
    """One step's body, from its `name:` line to the next `- name:` line."""
    match = re.search(
        rf"(?ms)^      - name: {re.escape(step_name)}\n(.*?)(?=^      - name: |\Z)", job
    )
    return match.group(1) if match else ""


@needs(".github/workflows/tests.yml")
def case_ci_runs_the_same_argumentless_command() -> None:
    """Criterion 6, CI half: what CI runs is what a local run runs. A gate
    whose CI form carries different flags verifies a different contract than
    the one the maintainer can run, and the difference would be invisible
    until the two disagreed about a release."""
    job = workflow_job("release-gate")
    step = named_step(job, "Run release gate")
    check(
        "the CI release-gate job exists",
        bool(job),
        "no 'release-gate:' job found in .github/workflows/tests.yml",
    )
    check(
        "CI runs the gate with no arguments - the same command a local run uses",
        "python scripts/release_gate.py" in step
        and "--root" not in step
        and "--write" not in step
        and "--release" not in step,
        step,
    )
    check(
        "CI asserts the PASS verdict line, not only an exit code",
        "RELEASE GATE: PASS" in step,
        step,
    )
    suite_step = named_step(job, "Release-gate suite")
    check(
        "CI runs this suite itself and requires its PASS line",
        "python scripts/test_release_gate.py" in suite_step and "^PASS:" in suite_step,
        suite_step,
    )


@needs(".github/workflows/tests.yml")
def case_ci_job_is_blocking_and_on_every_pull_request() -> None:
    """Criterion 7 (#153), in-repo half: the gate job must be able to block
    merges. A `continue-on-error` job reports its verdict but cannot stop a
    release, and release immutability means a botched release cannot be
    un-published, so advisory is no longer enough. The job must therefore NOT
    carry continue-on-error, must publish a stable status-check context (its
    `name:` field) a ruleset can require, and the workflow must run on
    pull_request and on push to the default branch.

    The other half of criterion 7 -- listing that context under the
    `protect-main` ruleset's required_status_checks -- is a GitHub ruleset
    edit outside this repository's tree. This case does not claim that half
    is done; it pins the preconditions the ruleset edit acts on, and notes
    the exact context string the operator must add."""
    job = workflow_job("release-gate")
    triggers = WORKFLOW.read_text("utf-8")[: WORKFLOW.read_text("utf-8").index("jobs:")]
    check(
        "the release-gate job is blocking (no continue-on-error)",
        "continue-on-error" not in job,
        job,
    )
    # workflow_job returns the body AFTER the job key, so the name: line sits
    # at the top of the body. The exact string is the status context GitHub
    # reports and the string the protect-main ruleset must list.
    check(
        "the release-gate job publishes the status context a ruleset can require",
        "name: Release gate (fit to release)" in job,
        job,
    )
    check(
        "the workflow runs on pull_request",
        "pull_request:" in triggers,
        triggers,
    )
    check(
        "the workflow runs on push (the default-branch trigger a required check needs)",
        "push:" in triggers,
        triggers,
    )
    if "continue-on-error" in job:
        note(
            "release-gate is non-blocking -- #153 criterion 7 requires it to block; "
            "a 'required' ruleset entry over a continue-on-error job gates nothing"
        )
    note(
        "criterion 7 ruleset half is operator-side: add status context "
        "'Release gate (fit to release)' to protect-main required_status_checks. "
        "Measured 2026-08-25 the ruleset still lists only linkcheck, "
        "residue-check, spec-conformance, validator (ubuntu-latest), "
        "validator (windows-latest)."
    )


@needs(".github/workflows/tests.yml")
def case_ci_control_drives_the_gate_red_for_the_right_reason() -> None:
    """Criterion 8: the control proves the refusal is real AND specific. Two
    different faults share one exit code -- the changeset control below the
    release-gate job documents exiting identically with and without its
    poison -- so the control must require the message that names the lockstep
    failure, and the failure count that proves it failed for one reason."""
    control = named_step(
        workflow_job("release-gate"),
        "Poison control - a drifted manifest version must be rejected",
    )
    check(
        "CI carries the release-gate poison control",
        bool(control),
        "no such step found under the release-gate job",
    )
    check(
        "the control runs the SHIPPED gate against the planted tree",
        "python scripts/release_gate.py --root" in control,
        control,
    )
    check(
        "the control plants a conforming changelog so G4 cannot share the refusal",
        "CHANGELOG.md" in control and "v1.2.0" in control,
        control,
    )
    check(
        "the control requires the lockstep-specific message, not only a non-zero exit",
        "'version drift'" in control,
        control,
    )
    check(
        "the control requires the refusal to name the drifted plugin",
        "control-plugin-drifted" in control,
        control,
    )
    check(
        "the control requires a single-reason failure, not incidental breakage",
        "1 stale surface(s)" in control,
        control,
    )


@needs(".github/workflows/tests.yml")
def case_control_tree_is_temporary_not_committed() -> None:
    """Criterion 9: a committed breaching fixture would sit inside the guarded
    tree and turn the real run permanently red, buying back green with an
    exclusion list - the hole the format gate's control comment describes."""
    control = named_step(
        workflow_job("release-gate"),
        "Poison control - a drifted manifest version must be rejected",
    )
    check(
        "the control builds its breaching tree under RUNNER_TEMP",
        'tree="$RUNNER_TEMP/' in control,
        control,
    )
    tracked = subprocess.run(
        ["git", "ls-files", "scripts/fixtures"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        check=False,
    ).stdout
    check(
        "no release-gate fixture tree is committed under scripts/fixtures",
        "release" not in tracked.lower(),
        tracked,
    )


# ------------------------------------------------------- #150 controls in CI
#
# Each new check ships its own poison control, and each control asserts its
# own distinguishing message rather than a bare non-zero exit - two faults
# share one exit code, which is the exact defect the vacuous changeset
# control documented in this file's history.


@needs(".github/workflows/tests.yml")
def case_ci_control_refuses_a_changeset_outside_the_workspace() -> None:
    step = named_step(
        workflow_job("release-gate"),
        "Poison control - a changeset outside the workspace must be rejected",
    )
    check(
        "CI carries the G2 plan-assembly poison control",
        bool(step),
        "no such step found under the release-gate job",
    )
    check(
        "the G2 control plants an out-of-workspace changeset",
        '"@mrbinnacle/skills"' in step and ".changeset/zzz-poison-plan.md" in step,
        step,
    )
    check(
        "the G2 control verifies the plant before trusting the verdict",
        "was not mutated" in step,
        step,
    )
    check(
        "the G2 control runs the SHIPPED gate against the planted tree",
        'python scripts/release_gate.py --root "$tree"' in step,
        step,
    )
    check(
        "the G2 control requires the assembly-specific message, not only a non-zero exit",
        "'not in the workspace'" in step and "'zzz-poison-plan.md'" in step,
        step,
    )
    check(
        "the G2 control requires a single-reason refusal",
        "'1 stale surface(s)'" in step,
        step,
    )


@needs(".github/workflows/tests.yml")
def case_ci_control_blocks_a_declared_release_over_unconsumed_changesets() -> None:
    step = named_step(
        workflow_job("release-gate"),
        "Poison control - unconsumed changesets must block a declared release",
    )
    check(
        "CI carries the G3 release-mode poison control",
        bool(step),
        "no such step found under the release-gate job",
    )
    check(
        "the G3 control first requires the ordinary run to PASS the same tree",
        "^RELEASE GATE: PASS" in step,
        step,
    )
    check(
        "the G3 control then drives the declared release red",
        "--release --root" in step,
        step,
    )
    check(
        "the G3 control requires the unconsumed-specific message",
        "'unconsumed changeset(s) remain at release time'" in step,
        step,
    )
    check(
        "the G3 control requires a single-reason refusal",
        "'1 stale surface(s)'" in step,
        step,
    )


@needs(".github/workflows/tests.yml")
def case_ci_control_refuses_an_unrolled_changelog() -> None:
    step = named_step(
        workflow_job("release-gate"),
        "Poison control - an unrolled changelog must be rejected",
    )
    check(
        "CI carries the G4 changelog poison control",
        bool(step),
        "no such step found under the release-gate job",
    )
    check(
        "the G4 control plants a version with no rolled section",
        '"version": "1.2.0"' in step and "v0.9.0" in step,
        step,
    )
    check(
        "the G4 control runs the SHIPPED gate against the planted tree",
        'python scripts/release_gate.py --root "$tree"' in step,
        step,
    )
    check(
        "the G4 control requires the dated-section-specific message",
        "'no dated section for version 1.2.0'" in step,
        step,
    )
    check(
        "the G4 control requires a single-reason refusal",
        "'1 stale surface(s)'" in step,
        step,
    )


# ------------------------------------------------------- #152 controls in CI


@needs(".github/workflows/tests.yml")
def case_ci_control_refuses_a_manifest_disagreeing_with_the_tree() -> None:
    step = named_step(
        workflow_job("release-gate"),
        "Poison control - a manifest that disagrees with the published tree must be rejected",
    )
    check(
        "CI carries the G5 manifest/tree poison control",
        bool(step),
        "no such step found under the release-gate job",
    )
    check(
        "the G5 control plants a ghost card the tree does not publish",
        '"source": "./skills/engineering"' in step
        and '"./ghost-card"' in step
        and "skills/engineering/.claude-plugin/plugin.json" in step
        and "alpha-card/SKILL.md" in step,
        step,
    )
    check(
        "the G5 control runs the SHIPPED gate at release against the planted tree",
        "release_gate.py --release --root" in step,
        step,
    )
    check(
        "the G5 control requires the manifest/tree-specific message",
        "'G5:'" in step and "'no card at the path'" in step and "'ghost-card'" in step,
        step,
    )
    check(
        "the G5 control requires a single-reason refusal",
        "'1 stale surface(s)'" in step,
        step,
    )


@needs(".github/workflows/tests.yml")
def case_ci_control_refuses_a_spec_violation_over_the_published_tree() -> None:
    step = named_step(
        workflow_job("release-gate"),
        "Poison control - a spec violation over the published tree must be rejected",
    )
    check(
        "CI carries the G6 spec-violation poison control",
        bool(step),
        "no such step found under the release-gate job",
    )
    check(
        "the G6 control plants the exact class that rejected two live cards",
        "broken: an unquoted scalar with a colon" in step,
        step,
    )
    check(
        "the G6 control makes the poison tree a git tree the validator can enumerate",
        "git -C \"$tree\" init" in step and "git -C \"$tree\" add" in step,
        step,
    )
    check(
        "the G6 control runs the SHIPPED gate at release against the planted tree",
        "release_gate.py --release --root" in step,
        step,
    )
    check(
        "the G6 control requires the spec-validator-specific message",
        "'G6:'" in step and "'external specification validator'" in step and "'Invalid YAML'" in step,
        step,
    )
    check(
        "the G6 control requires a single-reason refusal",
        "'1 stale surface(s)'" in step,
        step,
    )


@needs(".github/workflows/tests.yml")
def case_ci_control_refuses_a_mutable_workflow_ref() -> None:
    """Criterion 5: the pinning check reds when any `uses:` line is reverted to
    a mutable ref. The control reverts one pinned line back to a floating tag
    and requires the refusal to name the file, the ref, and itself."""
    step = named_step(
        workflow_job("release-gate"),
        "Poison control - a mutable workflow ref must be rejected",
    )
    check(
        "CI carries the G7 mutable-ref poison control",
        bool(step),
        "no such step found under the release-gate job",
    )
    check(
        "the G7 control reverts a pinned line to a mutable ref",
        "actions/setup-python@v5" in step,
        step,
    )
    pinned_in_step = set(re.findall(r"actions/checkout@([0-9a-f]{40})\b", step))
    check(
        "the G7 control keeps one line pinned so the control is not vacuous",
        bool(pinned_in_step),
        step,
    )
    pinned_elsewhere = set(
        re.findall(r"uses: actions/checkout@([0-9a-f]{40})\b", WORKFLOW.read_text("utf-8").replace(step, ""))
    )
    check(
        "the G7 control pins checkout to the SHA the workflow itself checks out with",
        bool(pinned_in_step) and pinned_in_step <= pinned_elsewhere,
        f"in the control: {sorted(pinned_in_step)}; elsewhere in tests.yml: {sorted(pinned_elsewhere)}",
    )
    check(
        "the G7 control runs the SHIPPED gate at release against the planted tree",
        "release_gate.py --release --root" in step,
        step,
    )
    check(
        "the G7 control requires the mutable-ref-specific message",
        "'G7:'" in step and "'mutable ref'" in step and "'actions/setup-python@v5'" in step,
        step,
    )
    check(
        "the G7 control requires the refusal to name the workflow file",
        "'control.yml'" in step,
        step,
    )
    check(
        "the G7 control requires a single-reason refusal",
        "'1 stale surface(s)'" in step,
        step,
    )


@needs(".github/workflows/tests.yml")
def case_ci_release_gate_sets_up_node_for_the_spec_validator() -> None:
    """The G6 control re-runs the external spec validator, which needs npx. The
    release-gate job must set up node -- and that line is itself a `uses:` that
    G7 re-asserts is pinned, closing the loop."""
    job = workflow_job("release-gate")
    check(
        "the release-gate job sets up node for npx",
        "actions/setup-node@" in job,
        job,
    )


# ------------------------------------------------------- #153 mode-awareness control
#
# Criterion 8: a control proves an ordinary ref and a release ref receive
# DIFFERENT check sets, by asserting a check that runs in one and not the
# other. The control builds two git trees from the same recipe -- one whose
# version changed (a release ref), one whose version did not (ordinary) --
# and runs the SHIPPED gate on each with NO --release flag, so the only thing
# that differs is the auto-detection. G3 (unconsumed changesets) must run on
# the release ref and refuse it, and must NOT run on the ordinary ref, which
# passes.


@needs(".github/workflows/tests.yml")
def case_ci_control_ordinary_and_release_refs_receive_different_check_sets() -> None:
    step = named_step(
        workflow_job("release-gate"),
        "Poison control - ordinary and release refs receive different check sets",
    )
    check(
        "CI carries the mode-awareness poison control",
        bool(step),
        "no such step found under the release-gate job",
    )
    check(
        "the control builds both refs from one recipe (make_tree)",
        "make_tree" in step,
        step,
    )
    check(
        "the control builds an ordinary ref whose version did not change",
        '"1.2.0"' in step and "ordinary" in step,
        step,
    )
    check(
        "the control builds a release ref whose version changed",
        "1.3.0" in step and "release" in step,
        step,
    )
    check(
        "the control forces a `main` base ref the detector can resolve",
        "branch -f main" in step,
        step,
    )
    check(
        "the control runs the SHIPPED gate WITHOUT --release on the ordinary ref",
        'python scripts/release_gate.py --root "$ordinary"' in step,
        step,
    )
    check(
        "the control requires the ordinary ref to PASS",
        "^RELEASE GATE: PASS" in step,
        step,
    )
    check(
        "the control requires the ordinary ref NOT to run G3",
        "the ordinary ref ran the release-only G3 check" in step,
        step,
    )
    check(
        "the control runs the SHIPPED gate WITHOUT --release on the release ref",
        'python scripts/release_gate.py --root "$release"' in step,
        step,
    )
    check(
        "the control requires the release ref to refuse on G3",
        "'unconsumed changeset'" in step,
        step,
    )
    check(
        "the control requires the release ref to refuse for one reason",
        "'1 stale surface(s)'" in step,
        step,
    )


# ----------------------------------------------------- #342 git missing, fail closed
#
# Measured 2026-10-02 on a Windows host: running the gate with --release under
# PATH=/usr/bin:/bin (which names no directory on Windows) gave exit 1, empty
# stdout, and FileNotFoundError on stderr -- a stack trace instead of the
# gate's own refusal. PR #341 fixed the test fixture that reached this state
# by accident and left the gate alone. The gate must refuse in its own words
# when git is unreachable, naming git and the check that could not run, in
# the same form as every other fail-closed input.


def no_git_env(empty_path: Path) -> dict[str, str]:
    """An environment in which `git` does not resolve.

    On POSIX ``empty_path`` holds no git. On Windows
    PATH=/usr/bin:/bin names no directory at all -- the measured #342 failure
    path -- so git is not found there either. SYSTEMROOT is carried through
    because a Windows child process needs it to start. python runs through
    sys.executable's absolute path and does not need PATH.
    """
    env = {"PYTHONUTF8": "1"}
    if os.name == "nt":
        env["PATH"] = "/usr/bin:/bin"
        for name in ("SYSTEMROOT", "SystemRoot"):
            if name in os.environ:
                env[name] = os.environ[name]
        return env
    env["PATH"] = str(empty_path)
    return env


def case_missing_git_refuses_in_its_own_words() -> None:
    """#342: with git unreachable the gate refuses in its own words, naming
    git as the missing dependency and the check that could not run, and no
    traceback reaches the reader. The tree is the seeded lockstep fixture the
    other refusal cases use, so G9 is the only check that needs git on this
    path -- --release short-circuits mode detection, G6 skips a tree with no
    skills/, and every everyday check passes."""
    with tempfile.TemporaryDirectory() as tmp:
        env = no_git_env(Path(tmp))
        root = seeded_tree(Path(tmp))
        result = run_gate_with_env(env, "--release", "--root", str(root))
        # A non-zero exit alone does not show a refusal: a gate that crashed
        # exits non-zero too, and that is what this path used to produce.
        check(
            "a release run with no git on PATH is refused",
            result.returncode != 0,
            result.stdout + result.stderr,
        )
        check(
            "the refusal names git as the missing dependency",
            "git" in result.stdout and "could not be run" in result.stdout,
            result.stdout,
        )
        check(
            "the refusal names the check that could not run",
            "G9:" in result.stdout,
            result.stdout,
        )
        check(
            "the git-unavailable refusal is the only fault in this tree",
            "1 stale surface(s)" in result.stdout,
            result.stdout,
        )
        check(
            "no traceback reaches the reader",
            "Traceback" not in result.stdout + result.stderr,
            result.stdout + result.stderr,
        )


def case_missing_git_also_refuses_the_mode_detection_path() -> None:
    """Ordinary mode (no --release) reaches git through release-mode
    detection before any G-check does. The gate must not treat a missing git
    as proof the ref is ordinary -- that would skip the release-only checks
    on a host where they cannot run. Fail closed: detection cannot prove the
    ref is ordinary, so release checks run and G9 reports the missing
    dependency in its own words."""
    with tempfile.TemporaryDirectory() as tmp:
        env = no_git_env(Path(tmp))
        root = seeded_tree(Path(tmp))
        result = run_gate_with_env(env, "--root", str(root))
        check(
            "an ordinary-mode run with no git on PATH is refused",
            result.returncode != 0,
            result.stdout + result.stderr,
        )
        check(
            "the ordinary-mode refusal still names git and G9",
            "git" in result.stdout and "could not be run" in result.stdout and "G9:" in result.stdout,
            result.stdout,
        )
        check(
            "no traceback reaches the reader on the mode-detection path",
            "Traceback" not in result.stdout + result.stderr,
            result.stdout + result.stderr,
        )


def case_missing_git_refuses_spec_conformance_in_its_own_words() -> None:
    """A published-tree release reaches G6 before G9. Missing git must make
    G6 report its unavailable dependency instead of treating it as a non-git
    fixture and silently skipping external specification conformance."""
    with tempfile.TemporaryDirectory() as tmp:
        env = no_git_env(Path(tmp))
        root = seeded_tree(Path(tmp))
        (root / "skills").mkdir()
        result = run_gate_with_env(env, "--release", "--root", str(root))
        check(
            "a published-tree release with no git on PATH is refused",
            result.returncode != 0,
            result.stdout + result.stderr,
        )
        check(
            "the spec-conformance refusal names git and G6",
            "G6: git could not be run" in result.stdout,
            result.stdout,
        )
        check(
            "no traceback reaches the reader on the spec-conformance path",
            "Traceback" not in result.stdout + result.stderr,
            result.stdout + result.stderr,
        )


def main() -> None:
    cases = (
        case_lockstep_passes,
        case_declared_but_different_version_is_refused,
        case_missing_declaration_is_refused,
        case_every_failure_reported_in_one_run,
        case_marketplace_version_is_not_read,
        case_absent_plugin_json_fails_closed,
        case_source_escaping_the_root_fails_closed,
        case_absent_package_fails_closed,
        case_unparseable_package_fails_closed,
        case_versionless_package_fails_closed,
        case_absent_manifest_fails_closed,
        case_unparseable_manifest_fails_closed,
        case_shape_broken_manifest_fails_closed,
        case_zero_plugins_rejected,
        case_out_of_workspace_changeset_is_refused,
        case_malformed_changeset_frontmatter_fails_closed,
        case_deliberate_empty_changeset_passes_with_malformed_control,
        case_valid_pending_changesets_pass_the_everyday_run,
        case_unconsumed_changesets_block_release_mode,
        case_release_mode_counts_every_remaining_changeset,
        case_release_mode_ignores_the_changeset_readme,
        case_missing_changelog_section_is_refused,
        case_undated_changelog_section_is_refused,
        case_absent_changelog_fails_closed,
        case_version_number_inside_a_larger_one_is_not_a_section_match,
        case_all_three_refusals_land_in_one_run,
        case_write_derives_every_entry_from_the_package,
        case_write_is_idempotent,
        case_write_fails_closed_on_unreadable_inputs,
        case_pi_install_pinned_to_the_version_passes,
        case_unpinned_pi_install_is_refused,
        case_pi_install_on_an_old_tag_is_refused,
        case_stale_settings_form_alone_is_refused,
        case_write_pins_every_pi_source,
        case_live_tree_in_lockstep,
        case_ci_runs_the_same_argumentless_command,
        case_ci_job_is_blocking_and_on_every_pull_request,
        case_ci_control_drives_the_gate_red_for_the_right_reason,
        case_control_tree_is_temporary_not_committed,
        case_ci_control_refuses_a_changeset_outside_the_workspace,
        case_ci_control_blocks_a_declared_release_over_unconsumed_changesets,
        case_ci_control_refuses_an_unrolled_changelog,
        case_manifest_and_tree_agree_passes_release,
        case_manifest_naming_a_missing_card_is_refused_at_release,
        case_unexposed_card_is_refused_at_release,
        case_g5_skips_when_nothing_is_published,
        case_manifest_naming_cards_with_no_skills_dir_is_refused,
        case_live_manifest_and_tree_agree,
        case_g6_reds_when_the_spec_validator_cannot_run,
        case_live_spec_conformance_when_npx_is_reachable,
        case_a_pinned_workflow_passes_release,
        case_a_mutable_workflow_ref_is_refused_at_release,
        case_an_abbreviated_sha_is_not_a_pin,
        case_a_local_action_is_not_in_scope,
        case_g7_skips_when_no_workflows,
        case_live_workflow_actions_are_pinned,
        case_ci_control_refuses_a_manifest_disagreeing_with_the_tree,
        case_ci_control_refuses_a_spec_violation_over_the_published_tree,
        case_ci_control_refuses_a_mutable_workflow_ref,
        case_ci_control_ordinary_and_release_refs_receive_different_check_sets,
        case_ci_release_gate_sets_up_node_for_the_spec_validator,
        case_a_version_bump_is_auto_detected_as_a_release_ref,
        case_an_ordinary_git_ref_with_a_changeset_passes,
        case_a_release_git_ref_with_unconsumed_changesets_fails,
        case_release_flag_still_forces_release_mode_on_a_fixture,
        case_non_semver_normal_form_version_is_refused_at_release,
        case_semver_normal_form_version_passes_g8,
        case_g8_is_release_only,
        case_dirty_tree_is_refused_at_release,
        case_clean_release_tree_passes_g9,
        case_g9_skips_a_fixture_with_no_head_commit,
        case_missing_git_refuses_in_its_own_words,
        case_missing_git_also_refuses_the_mode_detection_path,
        case_missing_git_refuses_spec_conformance_in_its_own_words,
    )
    for case in cases:
        case()
    print()
    for text in NOTES:
        print(f"NOT VERIFIED: {text}")
    if FAILURES:
        print(f"FAILED: {len(FAILURES)} case(s): " + ", ".join(FAILURES))
        raise SystemExit(1)
    print(
        f"PASS: release gate verified across {len(cases)} contract case(s) - "
        "seeded trees, the live tree, and the CI wiring - every refusal "
        "asserting its own message, never only a non-zero exit."
    )


if __name__ == "__main__":
    main()
