#!/usr/bin/env python3
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "render_hud_lanes.py"
SVG = "site/hud-lanes-dark.svg"
SVGS = [f"site/hud-lanes-{s}.svg" for s in ("light", "light-narrow", "dark", "dark-narrow")]


def export(root: Path, *args: str) -> tuple[int, str]:
    run = subprocess.run([sys.executable, str(SCRIPT), *args, "--root", str(root)],
                         capture_output=True, text=True, encoding="utf-8")
    return run.returncode, (run.stdout + run.stderr).strip().rpartition("\n")[2]


def edit(root: Path, name: str, old: str, new: str) -> None:
    path = root / name
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise SystemExit(f"FAIL: the fixture text {old!r} is not in {name}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def clear(root: Path) -> None:
    for name in SVGS:
        (root / name).write_bytes(b"")


def plain_run_failures() -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copytree(ROOT / "site", root / "site")
        clear(root)
        code, out = export(root)
        wrong = [name for name in SVGS if (root / name).read_bytes() != (ROOT / name).read_bytes()]
    return [f"a plain run: got exit {code}, wrong bytes in {wrong}: {out}"] if code or wrong else []


def default_root_failures() -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        run = subprocess.run([sys.executable, str(SCRIPT), "--check"], cwd=tmp,
                             capture_output=True, text=True, encoding="utf-8")
    return [f"--check with no --root: got exit {run.returncode}: {run.stdout + run.stderr}"] if run.returncode else []


def escaped_text_failures() -> list[str]:
    failures: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copytree(ROOT / "site", root / "site")
        edit(root, "site/hud.html", "</span> Your thoughts.", "</span> R&amp;D thoughts.")
        edit(root, "site/hud.html", ">Log. Your thought", ">Log. R&amp;D thought")
        export(root)
        svg = (root / SVG).read_text(encoding="utf-8")
        for label, text in (("an escaped caption", ">R&amp;D thoughts."), ("an escaped title", 'aria-label="Log. R&amp;D thought')):
            if text not in svg:
                failures.append(f"{label}: {text!r} is not in {SVG}")
    return failures


def main() -> int:
    # Skip the second if the first fails: it could write its sample text into the real pictures.
    failures = plain_run_failures() or escaped_text_failures()
    failures += default_root_failures()
    cases = (
        ("the committed pictures", lambda root: None, 0, "PASS"),
        ("a caption edited on the page", lambda root: edit(root, "site/hud.html", "Your thoughts.", "Your ideas."), 1, SVG),
        ("a colour edited in the styles", lambda root: edit(root, "site/style.css", "--bg: #1E2020", "--bg: #000000"), 1, SVG),
        ("a deleted picture", lambda root: (root / SVG).unlink(), 1, f"out of date: {SVG}"),
        ("four stale pictures", clear, 1, "out of date: " + ", ".join(SVGS)),
        ("a page with two lanes", lambda root: edit(root, "site/hud.html", '<figure class="lane">', "<figure>"), 1, "found 2"),
    )
    for label, change, want, text in cases:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / "site", root / "site")
            change(root)
            code, out = export(root, "--check")
            if code != want or text not in out:
                failures.append(f"{label}: want exit {want} with {text!r}, got exit {code}: {out}")
    for failure in failures:
        print(f"FAIL: {failure}")
    if failures:
        return 1
    print("PASS: HUD lane export suite")
    return 0


if __name__ == "__main__":
    sys.exit(main())
