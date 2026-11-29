#!/usr/bin/env python3
"""Tests for render_hud_lanes.py: the committed pictures match site/hud.html, and a stale one fails."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "render_hud_lanes.py"
SVG = "site/hud-lanes-dark.svg"


def check(root: Path) -> tuple[int, str]:
    run = subprocess.run([sys.executable, str(SCRIPT), "--check", "--root", str(root)],
                         capture_output=True, text=True, encoding="utf-8")
    return run.returncode, run.stdout + run.stderr


def edit(root: Path, name: str, old: str, new: str) -> None:
    path = root / name
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise SystemExit(f"FAIL: the fixture text {old!r} is not in {name}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def main() -> int:
    failures: list[str] = []
    cases = (
        ("the committed pictures", lambda root: None, 0, "PASS"),
        ("a caption edited on the page", lambda root: edit(root, "site/hud.html", "Your thoughts.", "Your ideas."), 1, SVG),
        ("a colour edited in the styles", lambda root: edit(root, "site/style.css", "--bg: #1E2020", "--bg: #000000"), 1, SVG),
        ("a deleted picture", lambda root: (root / SVG).unlink(), 1, SVG),
        ("a page with two lanes", lambda root: edit(root, "site/hud.html", '<figure class="lane">', "<figure>"), 1, "found 2"),
    )
    for label, change, want, text in cases:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / "site", root / "site")
            change(root)
            code, out = check(root)
            if code != want or text not in out:
                failures.append(f"{label}: want exit {want} with {text!r}, got exit {code}: {out.strip()}")
    for failure in failures:
        print(f"FAIL: {failure}")
    if failures:
        return 1
    print(f"PASS: HUD lane export suite, {len(cases)} checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
