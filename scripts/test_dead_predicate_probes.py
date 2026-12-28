#!/usr/bin/env python3
"""Run the dead-predicate probes as written, from a folder that holds its own json.py.

A probe runs in the project under inspection, so it must not import that project's files.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

PROBES = Path(__file__).resolve().parent.parent / "skills" / "meta" / "dead-predicate" / "probes.md"
PYTHON = shlex.quote(Path(sys.executable).as_posix())
RULES = {"rules": [{"skill": "plan", "patterns": ["\bplan", r"\bplan\b"]}, {"skill": "ship", "patterns": ["ship"]}]}
EXPECTED = (
    "rule[0] pattern[0] holds literal '\\x08', meant \\b\n",
    "plan ['\\\\bplan\\\\b']\n",
    "JSON valid\n",
)


def main() -> int:
    text = PROBES.read_text(encoding="utf-8")
    probes = re.findall(r"^```sh\n(python .*?)^```", text, re.DOTALL | re.MULTILINE)
    probes += re.findall(r"^`(python [^`]*)`", text, re.MULTILINE)
    assert len(probes) == len(EXPECTED), f"found {len(probes)} probe(s)"
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        for name in ("json", "re", "os"):
            (project / f"{name}.py").write_text("raise SystemExit('the project\\'s own file ran')\n", encoding="utf-8")
        rules = project / "rules.json"
        rules.write_text(json.dumps(RULES), encoding="utf-8")
        for probe, expected in zip(probes, EXPECTED):
            result = subprocess.run(
                ["bash", "-c", probe.replace("python", PYTHON, 1)],
                cwd=project, env={**os.environ, "RULES": str(rules)}, capture_output=True, text=True,
            )
            assert result.stdout == expected, f"{probe[:60]!r}: {result.stdout!r} {result.stderr!r}"
    print(f"PASS: {len(probes)} probe(s) work and import nothing from the folder they run in")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
