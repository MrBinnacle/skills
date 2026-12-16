#!/usr/bin/env python3
"""Suite for scripts/ci_local.py.

Each case writes a fixture workflow and runs the script as a maintainer does.
The states it must tell apart:

  - a passing step and a failing step: exit 1, the failure named;
  - step env, RUNNER_TEMP and GITHUB_BASE_REF reach the step;
  - pull_request-only, uses:, global-install and git-fetch steps are skipped,
    and so is a step that reads what a skipped step wrote;
  - a step after a skipped global install runs without its *_STRICT env flag and
    says so, and keeps the flag when nothing was skipped;
  - git init makes master, as on the hosted runner;
  - an unmodelled step key or if: condition is refused, not run;
  - a filter that leaves nothing to run exits non-zero and names the jobs;
  - a job with a shallow CI checkout is named, and a full-history one is not;
    a checkout of another repository does not count, the last checkout of
    this one decides, and an expression depth is named as unknown;
  - the tally names the commit and any uncommitted changes, and a tree that
    changed during the run exits 1, whichever way it changed.

Run directly:  python scripts/test_ci_local.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "ci_local.py"
FAILURES: list[str] = []
CHECKED: list[str] = []

WORKFLOW = """\
jobs:
  alpha:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Env reaches the step
        env:
          FIXTURE_VALUE: seen
        run: |
          test "$FIXTURE_VALUE" = seen
          test -d "$RUNNER_TEMP"
          test "$GITHUB_BASE_REF" = main
      - name: Ubuntu only
        if: matrix.os == 'ubuntu-latest'
        run: echo ubuntu
      - name: PR only
        if: github.event_name == 'pull_request'
        run: exit 7
      - name: Install a tool
        run: npm install --global left-pad
      - name: Fetch
        run: |
          git fetch origin main > "$RUNNER_TEMP/fetched"
      - name: Reads what Fetch wrote
        run: cat "$RUNNER_TEMP/fetched"
      - name: Git init makes master
        run: |
          git init -q "$RUNNER_TEMP/repo"
          git -C "$RUNNER_TEMP/repo" symbolic-ref HEAD | grep -qx refs/heads/master
      - name: Strict after a skipped install
        env:
          FIXTURE_STRICT: "1"
        run: test -z "${FIXTURE_STRICT:-}"
  beta:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - name: Broken step
        run: exit 3
      - name: Installs into a venv
        run: echo pip install left-pad
"""


def check(label: str, ok: bool, detail: str = "") -> None:
    CHECKED.append(label)
    if not ok:
        FAILURES.append(f"{label}: {detail}")


def run(workflow: str, *args: str) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "tests.yml"
        path.write_text(workflow, encoding="utf-8")
        return subprocess.run([sys.executable, str(SCRIPT), "--workflow", str(path), *args],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")


READ_ONLY_FILE_WORKFLOW = """\
jobs:
  alpha:
    runs-on: ubuntu-latest
    steps:
      - name: Leaves a read-only file
        run: |
          touch "$RUNNER_TEMP/object"
          chmod 444 "$RUNNER_TEMP/object"
      - name: A later step in the job shares the folder
        run: test -f "$RUNNER_TEMP/object"
"""


def leaves_nothing_in_temp() -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        workflow = Path(tmp) / "tests.yml"
        workflow.write_text(READ_ONLY_FILE_WORKFLOW, encoding="utf-8")
        temp = Path(tmp) / "temp"
        temp.mkdir()
        env = {**os.environ, "TEMP": str(temp), "TMP": str(temp), "TMPDIR": str(temp)}
        done = subprocess.run([sys.executable, str(SCRIPT), "--workflow", str(workflow)], capture_output=True, env=env)
        return done.returncode == 0 and list(temp.iterdir()) == []


def tree_state_cases() -> None:
    """Run a copy of the script from a fixture repo, so its steps can edit tracked code."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp) / "repo"
        (root / "scripts").mkdir(parents=True)
        shutil.copy(SCRIPT, root / "scripts" / "ci_local.py")
        (root / "code.py").write_text("limit = 5\n", encoding="utf-8")
        workflow = Path(tmp) / "flow.yml"

        def git(*args: str) -> str:
            return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout.strip()

        def gate(*steps: str, extra: tuple[str, ...] = ()) -> subprocess.CompletedProcess[str]:
            body = "".join(f"      - name: S{i}\n        run: {step}\n" for i, step in enumerate(steps, 1))
            workflow.write_text(f"jobs:\n  a:\n    steps:\n{body}", encoding="utf-8")
            return subprocess.run([sys.executable, "scripts/ci_local.py", "--workflow", str(workflow), *extra], cwd=root,
                                  capture_output=True, text=True, encoding="utf-8", errors="replace")

        git("init", "-q")
        git("add", "code.py", "scripts")
        git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "fixture")
        head = git("rev-parse", "--short", "HEAD")

        clean = gate("exit 0")
        check("a clean run names its commit", clean.returncode == 0 and f"failed at {head}, workflow " in clean.stdout,
              clean.stdout + clean.stderr)

        def label(*steps: str, extra: tuple[str, ...] = ()) -> str:
            done = gate(*(steps or ("exit 0",)), extra=extra)
            check("a label case passes", done.returncode == 0, done.stdout + done.stderr)
            return done.stdout.rstrip().splitlines()[-1].split(" failed at ")[1]

        base = label()
        check("the same inputs give the same label", label() == base, base)
        # The defect (2026-12-15): each input below changed what ran, and the label stayed the same.
        new = root / "new.py"
        new.write_text("limit = 1\n", encoding="utf-8")
        one = label()
        new.write_text("limit = 2\n", encoding="utf-8")
        two = label()
        check("an untracked file is named as uncommitted", "plus uncommitted changes" in one, one)
        check("editing an untracked file changes the label", one != two, f"{one} / {two}")
        new.unlink()
        private = root / "PRIVATE.md"
        with (root / ".git" / "info" / "exclude").open("a", encoding="utf-8") as exclude:
            exclude.write("PRIVATE.md\n.gitnexus/\n")
        private.write_text("a\n", encoding="utf-8")
        one = label()
        private.write_text("b\n", encoding="utf-8")
        two = label()
        check("a private file is named", ", private files " in one and "uncommitted" not in one, one)
        check("editing a private file changes the label", one != two, f"{one} / {two}")
        voided = gate("echo c > PRIVATE.md")
        check("a private file changed during the run voids it", voided.returncode == 1 and "VOID" in voided.stdout,
              voided.stdout + voided.stderr)
        private.unlink()
        (root / ".gitnexus").mkdir()
        cache = gate("echo x > .gitnexus/meta.json")
        check("a tool cache written during the run does not void it", cache.returncode == 0, cache.stdout)
        check("another step list changes the label", label("exit 0", "exit 0") != base, base)
        part = label("exit 0", "exit 0", extra=("--match", "S2"))
        check("a filtered run says so", "only 1 of 2 steps (--match 'S2')" in part, part)
        changed = gate("echo 'limit = None' >> code.py")
        check("a tree changed during the run voids it", changed.returncode == 1 and "VOID" in changed.stdout,
              changed.stdout + changed.stderr)
        dirty = gate("exit 0")
        check("a dirty tree is named and does not fail",
              dirty.returncode == 0 and f"failed at {head} plus uncommitted changes" in dirty.stdout
              and "VOID" not in dirty.stdout, dirty.stdout + dirty.stderr)
        restored = gate("git checkout code.py")
        check("a dirty tree cleaned during the run voids it", restored.returncode == 1 and "VOID" in restored.stdout,
              restored.stdout + restored.stderr)
        # Start and end match here; only the check after each step sees the mutant.
        round_trip = gate("echo 'limit = None' >> code.py", "git checkout code.py")
        check("a mutant written and restored inside a clean run voids it",
              round_trip.returncode == 1 and "VOID: the tree changed during the run, first seen after a[0] S1"
              in round_trip.stdout, round_trip.stdout + round_trip.stderr)
        twice = gate("echo 'limit = None' >> code.py", "echo 'limit = 0' >> code.py")
        check("a run changed by two steps names the first", twice.returncode == 1
              and "first seen after a[0] S1;" in twice.stdout, twice.stdout + twice.stderr)


def private_file_cases() -> None:
    """A case that needs an unpublished file is skipped aloud, and the gate turns the skip into a failure."""
    suite = ("from private_files import needs\n"
             "@needs('NOT-PUBLISHED.md')\ndef case_private(): raise SystemExit('ran')\n"
             "@needs('scripts')\ndef case_public(): print('public ran')\n"
             "case_private(); case_public(); print('PASS: suite')\n")
    with tempfile.TemporaryDirectory() as tmp:
        scripts = Path(tmp) / "scripts"
        scripts.mkdir()
        shutil.copy(SCRIPT.parent / "private_files.py", scripts)
        (scripts / "suite.py").write_text(suite, encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k != "REQUIRE_PRIVATE_FILES"}

        def outcome(**extra: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run([sys.executable, str(scripts / "suite.py")], capture_output=True, text=True,
                                  encoding="utf-8", env={**env, **extra})

        absent = outcome()
        check("an absent private file skips its case, runs the next and says the pass is partial",
              absent.returncode == 0 and "SKIP case_private: needs NOT-PUBLISHED.md" in absent.stdout
              and "public ran" in absent.stdout and "PARTIAL: 1 case(s) skipped" in absent.stdout, absent.stdout)
        required = outcome(REQUIRE_PRIVATE_FILES="1")
        check("the gate's setting runs the case anyway", required.returncode == 1 and "SKIP" not in required.stdout,
              required.stdout + required.stderr)
        (Path(tmp) / "NOT-PUBLISHED.md").write_text("", encoding="utf-8")
        present = outcome()
        check("a present private file runs its case", "ran" in present.stderr and "PARTIAL" not in present.stdout,
              present.stdout + present.stderr)
    step = "jobs:\n  a:\n    steps:\n      - name: S\n        run: test \"$REQUIRE_PRIVATE_FILES\" = 1\n"
    gate = run(step)
    check("ci_local requires the private files", gate.returncode == 0, gate.stdout + gate.stderr)


def main() -> int:
    check("a step's temp folder goes, read-only files included", leaves_nothing_in_temp())

    whole = run(WORKFLOW)
    check("a failing step fails the run", whole.returncode == 1, f"rc={whole.returncode}")
    check("the failure is named", "FAILED beta[1] Broken step" in whole.stdout, whole.stdout)
    check("env and runner variables reach the step", "PASS rc=0 alpha[1] Env reaches the step" in whole.stdout,
          whole.stdout + whole.stderr)
    check("ubuntu-only steps run", "PASS rc=0 alpha[2] Ubuntu only" in whole.stdout, whole.stdout)
    for name in ("PR only", "Install a tool", "Fetch"):
        check(f"{name} is skipped", f"] {name} (" in whole.stdout, whole.stdout)
    check("a step needing a skipped step's output is skipped",
          "SKIP alpha[6] Reads what Fetch wrote (needs $RUNNER_TEMP/fetched from skipped step 5)" in whole.stdout,
          whole.stdout)
    check("git init makes master as on the runner", "PASS rc=0 alpha[7] Git init makes master" in whole.stdout,
          whole.stdout)
    check("a strict flag is dropped after a skipped global install, with a note",
          "NOTE alpha[8] Strict after a skipped install: runs without FIXTURE_STRICT: step 4" in whole.stdout
          and "PASS rc=0 alpha[8] Strict after a skipped install" in whole.stdout, whole.stdout)
    check("a pip install step runs", "PASS rc=0 beta[2] Installs into a venv" in whole.stdout, whole.stdout)
    check("the tally counts runs and skips", "6 ran, 4 skipped, 1 failed" in whole.stdout, whole.stdout)
    no_install = run(WORKFLOW.replace("npm install --global left-pad", "echo tool"), "--match", "Strict after")
    check("the strict flag reaches the step when no global install was skipped",
          "FAIL rc=1 alpha[8] Strict after a skipped install" in no_install.stdout and "NOTE alpha[8]" not in no_install.stdout,
          no_install.stdout)

    check("a shallow CI checkout is named", "NOTE alpha: CI checks out with fetch-depth 1" in whole.stdout,
          whole.stdout)
    check("a full-history checkout is not named", "NOTE beta" not in whole.stdout, whole.stdout)

    full = "      - uses: actions/checkout@v4\n        with:\n          fetch-depth: 0\n"
    other = "      - uses: actions/checkout@v4\n        with:\n          repository: o/other\n"
    side = WORKFLOW.replace(full, full + other)
    check("another repository's checkout does not count", "NOTE beta" not in run(side, "--list").stdout, side)
    later = WORKFLOW.replace("      - uses: actions/checkout@v4\n      - name: Env",
                             "      - uses: actions/checkout@v4\n" + full + "      - name: Env")
    check("the last checkout decides", "NOTE alpha" not in run(later, "--list").stdout, later)
    vendored = WORKFLOW.replace("      - uses: actions/checkout@v4\n      - name: Env",
                                "      - uses: actions/checkout-extra@v1\n      - name: Env")
    check("only actions/checkout counts", "NOTE alpha" not in run(vendored, "--list").stdout, vendored)
    expr = WORKFLOW.replace("fetch-depth: 0", "fetch-depth: ${{ inputs.depth }}")
    listed = run(expr, "--list")
    check("an expression depth is unknown, not a crash",
          listed.returncode == 0 and "NOTE beta: CI checks out with fetch-depth unknown" in listed.stdout,
          listed.stdout + listed.stderr)

    alpha = run(WORKFLOW, "--job", "alpha")
    check("a green job exits 0", alpha.returncode == 0, alpha.stdout + alpha.stderr)

    listing = run(WORKFLOW, "--list")
    check("--list runs nothing", listing.returncode == 0 and "PASS" not in listing.stdout, listing.stdout)
    check("--list marks skips", "alpha[3] PR only  (skip: if:" in listing.stdout, listing.stdout)

    empty = run(WORKFLOW, "--match", "no such step")
    check("an empty selection is not a pass", empty.returncode == 1, f"rc={empty.returncode}")
    # #706: a verifier passed a job name to --match and got 0 steps and no hint.
    by_job = run(WORKFLOW, "--match", "alpha")
    check("an empty selection names the jobs and what each flag filters",
          by_job.returncode == 1 and "Jobs: alpha, beta." in by_job.stderr
          and "--match filters step names, --job selects a job" in by_job.stderr, by_job.stdout + by_job.stderr)
    empty_list = run(WORKFLOW, "--list", "--match", "no such step")
    check("--list with a filter that selects nothing exits 1", empty_list.returncode == 1,
          f"rc={empty_list.returncode}\n{empty_list.stdout}{empty_list.stderr}")

    unknown_key = run(WORKFLOW.replace("        run: exit 3", "        working-directory: sub\n        run: exit 3"))
    check("an unmodelled key is refused", unknown_key.returncode != 0 and "working-directory" in unknown_key.stderr,
          unknown_key.stdout + unknown_key.stderr)
    unknown_if = run(WORKFLOW.replace("matrix.os == 'ubuntu-latest'", "runner.os == 'Windows'"))
    check("an unmodelled if: is refused", unknown_if.returncode != 0 and "runner.os" in unknown_if.stderr,
          unknown_if.stdout + unknown_if.stderr)

    tree_state_cases()
    private_file_cases()

    if FAILURES:
        print("FAIL: ci_local suite")
        for failure in FAILURES:
            print(f"  {failure}")
        return 1
    print(f"PASS: ci_local suite, {len(CHECKED)} checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
