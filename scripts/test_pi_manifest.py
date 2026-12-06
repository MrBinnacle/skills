"""Pi package manifest contract.

`pi install git:github.com/MrBinnacle/skills` reads the `pi` key of the root
`package.json`. Without that key Pi loads the cards from `skills/` and none
of the extensions in `mechanisms/` (observed with Pi 1.5.0 on 2026-11-08).

This suite checks the published bytes, not a Pi run:
1. The keyword `pi-package` is present.
2. The declared skill paths hold every shipped card and no other `SKILL.md`.
3. The declared extension globs match exactly the `mechanisms/*/index.ts` files.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_scoreboard import iter_skill_dirs  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def declared(manifest: dict, key: str) -> list[str]:
    value = manifest.get("pi", {}).get(key)
    if not isinstance(value, list) or not value:
        raise AssertionError(f"package.json pi.{key} must be a non-empty list")
    return value


def outside(path: str) -> bool:
    """A declared path that is absolute, climbs, or names a drive or stream leaves the package."""
    return (not path or path.startswith("/") or "\\" in path or ":" in path
            or any(part == ".." for part in path.split("/")))


def exact(root: Path, path: Path) -> bool:
    """Every component below root exists under exactly this name; a Windows lookup ignores case."""
    here = root
    for part in path.relative_to(root).parts:
        if not here.is_dir() or part not in {c.name for c in here.iterdir()}:
            return False
        here = here / part
    return True


def strict_constant(name: str):
    raise ValueError(f"{name} is not valid JSON")


def check(root: Path) -> list[str]:
    if not exact(root, root / "package.json"):
        return ["package.json is absent (exact name)"]
    manifest = json.loads((root / "package.json").read_text(encoding="utf-8"), parse_constant=strict_constant)
    if not isinstance(manifest, dict):
        return ["package.json is not an object"]
    errors = []
    keywords = manifest.get("keywords", [])
    if not isinstance(keywords, list) or not all(isinstance(k, str) for k in keywords):
        errors.append("package.json keywords is not a list of strings")
    elif "pi-package" not in keywords:
        errors.append("package.json keywords lacks pi-package")
    try:
        skill_paths = declared(manifest, "skills")
        extension_globs = declared(manifest, "extensions")
    except AssertionError as exc:
        return errors + [str(exc)]
    bad = [p for p in skill_paths + extension_globs if not isinstance(p, str) or outside(p)]
    if bad:
        return errors + [f"package.json pi paths leave the package: {bad}"]
    errors += [f"pi.skills path {d} does not exist under that exact name"
               for d in skill_paths if not exact(root, root / d.removeprefix("./"))]
    if not exact(root, root / "skills"):
        return errors + ["skills directory is absent (exact name)"]
    loaded = {p.parent.resolve() for d in skill_paths
              for p in (root / d).rglob("SKILL.md", case_sensitive=True) if p.is_file() and exact(root, p)}
    shipped = {p.resolve() for p in iter_skill_dirs(root)}
    errors += [f"shipped card not under pi.skills: {p.name}" for p in sorted(shipped - loaded)]
    errors += [f"pi.skills loads an unshipped card: {p.name}" for p in sorted(loaded - shipped)]
    matched = {p.resolve() for g in extension_globs for p in root.glob(g.removeprefix("./"), case_sensitive=True)}
    errors += [f"pi.extensions matches a non-file or an inexact name: {p}"
               for p in sorted(matched) if not (p.is_file() and exact(root.resolve(), p))]
    present = {p.resolve() for p in (root / "mechanisms").glob("*/index.ts", case_sensitive=True)
               if p.is_file() and exact(root, p)}
    errors += [f"mechanism not under pi.extensions: {p.parent.name}" for p in sorted(present - matched)]
    errors += [f"pi.extensions matches a non-mechanism file: {p}" for p in sorted(matched - present)]
    return errors


def main() -> int:
    errors = check(ROOT)
    for e in errors:
        print(f"FAIL {e}")
    print("PASS pi manifest" if not errors else f"{len(errors)} failure(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
