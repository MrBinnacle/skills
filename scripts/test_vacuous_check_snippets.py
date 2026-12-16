#!/usr/bin/env python3
"""Run rule 4's RIGHT example, read straight out of the vacuous-check SKILL.md.

The block is a guard a reader copies, so a defect in it ships to every copy.
This suite takes the probe and the RIGHT lines from the card as written, runs
them under `sh` against fixture files, and checks the exit status and lines a
copied guard must produce. Nothing here restates the card's logic, so the card
and its check cannot drift apart.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CARD = Path(__file__).resolve().parent.parent / "skills" / "engineering" / "vacuous-check"
RULE4 = re.compile(r"^### 4\..*?^```sh\n(.*?)^```", re.DOTALL | re.MULTILINE)


def right_example() -> str:
    """The probe definition plus everything after the `# RIGHT` comment."""
    text = (CARD / "SKILL.md").read_text(encoding="utf-8")
    match = RULE4.search(text)
    assert match, "rule 4 sh fence not found in SKILL.md"
    lines = match.group(1).splitlines()
    probe = [ln for ln in lines if ln.startswith("probe()")]
    assert len(probe) == 1, f"expected one probe() line, found {len(probe)}"
    starts = [i for i, ln in enumerate(lines) if ln.startswith("# RIGHT")]
    assert len(starts) == 1, f"expected one # RIGHT line, found {len(starts)}"
    return "\n".join(probe + lines[starts[0] + 1 :]) + "\n"


def run(script: str, marker: str, control: str, s1: str, s2: str,
        literal_dash: bool = True, stdin: str = "") -> tuple[int, list[str]]:
    work = tempfile.mkdtemp(prefix="vc-")
    try:
        files = {"good.txt": "MARK-OK\n", "hit.txt": "MARK-OK\n", "plain.txt": "nothing\n",
                 "-hit.txt": "MARK-OK\n", "hgood.txt": "x -flag\n", "hhit.txt": "-flag\n"}
        if literal_dash:
            files["-"] = "MARK-OK\n"
        for name, body in files.items():
            Path(work, name).write_text(body, encoding="utf-8")
        os.mkdir(os.path.join(work, "adir"))
        env = {**os.environ, "MARKER": marker, "KNOWN_GOOD": control, "SUSPECT_1": s1, "SUSPECT_2": s2}
        proc = subprocess.run(["sh", "-c", script], cwd=work, env=env, input=stdin, capture_output=True, text=True, timeout=30)
        return proc.returncode, proc.stdout.splitlines()
    finally:
        shutil.rmtree(work)


# name, MARKER, KNOWN_GOOD, SUSPECT_1, SUSPECT_2, expected exit, expected stdout lines
# Optional final fields override literal-dash fixture presence and stdin.
CASES = (
    ("hit and true negative", "MARK-OK", "good.txt", "hit.txt", "plain.txt", 0, ["HIT hit.txt", "MISS plain.txt"]),
    ("missing suspect fails the run", "MARK-OK", "good.txt", "hit.txt", "missing.txt", 2, ["HIT hit.txt", "ERROR missing.txt"]),
    ("directory suspect fails the run", "MARK-OK", "good.txt", "plain.txt", "adir", 2, ["MISS plain.txt", "ERROR adir"]),
    ("empty suspect fails the run", "MARK-OK", "good.txt", "hit.txt", "", 2, ["HIT hit.txt", "ERROR "]),
    ("missing control voids the batch", "MARK-OK", "nogood.txt", "hit.txt", "plain.txt", 1, ["HARNESS BROKEN, findings void"]),
    ("mistyped marker voids the batch", "MARK-0K", "good.txt", "hit.txt", "plain.txt", 1, ["HARNESS BROKEN, findings void"]),
    ("hyphen-named suspect is read as a file", "MARK-OK", "good.txt", "-hit.txt", "plain.txt", 0, ["HIT -hit.txt", "MISS plain.txt"]),
    ("hyphen-led marker is read as a pattern", "-flag", "hgood.txt", "hhit.txt", "plain.txt", 0, ["HIT hhit.txt", "MISS plain.txt"]),
    ("literal dash is a file, not empty stdin", "MARK-OK", "good.txt", "-", "plain.txt", 0, ["HIT -", "MISS plain.txt"]),
    ("absent literal dash cannot match stdin", "MARK-OK", "good.txt", "-", "plain.txt", 2, ["ERROR -", "MISS plain.txt"], False, "MARK-OK\n"),
)


def main() -> int:
    if shutil.which("sh") is None:
        print("FAIL: no sh on PATH, so the card's example could not run")
        return 1
    script = right_example()
    failed = []
    for name, marker, control, s1, s2, want_rc, want_out, *extra in CASES:
        rc, out = run(script, marker, control, s1, s2, *extra)
        if rc != want_rc or out != want_out:
            failed.append(f"{name}: exit {rc} (want {want_rc}), stdout {out} (want {want_out})")
    if failed:
        print("FAIL:\n  " + "\n  ".join(failed))
        return 1
    print(f"PASS: {len(CASES)} cases ran the card's rule 4 RIGHT example: " + "; ".join(c[0] for c in CASES))
    return 0


if __name__ == "__main__":
    sys.exit(main())
