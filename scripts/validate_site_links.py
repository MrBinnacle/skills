#!/usr/bin/env python3
"""Check that every link on the Pages site resolves, anchors included.

lychee checks that a URL answers. It does not check the part after `#`, so a
link to a README heading that was renamed or moved keeps passing while the
reader lands at the top of the wrong page. That happened: #324 moved four
README sections to CATALOG.md and the site kept linking to all four
(a private audit, S498 finding F4).

This script resolves each link against the working tree instead of the network:

- `#id` must name an `id` on the page itself.
- A relative `href`, `src` or `srcset` (one URL, no descriptors) must resolve the way the deploy resolves it: a file
  inside `site/`, or a file a `cp <src> _site/<path>` line in
  .github/workflows/pages.yml copies there. Each path part must match the name on
  disk exactly, the target must be a file, and a `../` path is refused. A `#id` after
  it must name an `id` on that page of `site/`.
- `https://github.com/MrBinnacle/skills` links resolve to a file in this
  repository (`/blob/main/<path>`, or README.md for the bare repository URL),
  and a fragment must equal the GitHub slug of a heading in that file.
  `#readme` on the bare repository URL is GitHub's own anchor and is accepted.

Other hosts are lychee's job and are skipped here.

Exit 0 with a `PASS:` line, or 1 with one line per broken link.
"""
from __future__ import annotations

import argparse
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

REPO_URL = "https://github.com/MrBinnacle/skills"
BLOB_PREFIX = REPO_URL + "/blob/main/"


PAGES_WORKFLOW = ".github/workflows/pages.yml"


def landing_page(root: Path = Path(__file__).resolve().parent.parent) -> str:
    """site/index.html as a visitor copies it: `<wbr>` marks where a phone may break a line and copies as nothing."""
    return (root / "site" / "index.html").read_text(encoding="utf-8").replace("<wbr>", "")


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.refs: list[str] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, value in attrs:
            if value is None:
                continue
            if name == "id":
                self.ids.add(value)
            elif name in ("href", "src", "srcset"):
                self.refs.append(value)


def deploy_copies(workflow: str) -> dict[str, str]:
    """Map each published path a `cp` line in pages.yml writes into _site/ to its source."""
    copies: dict[str, str] = {}
    for line in workflow.splitlines():
        words = line.split()
        if len(words) < 3 or words[0] != "cp" or words[1].startswith("-") or not words[-1].startswith("_site/"):
            continue
        dest = words[-1][len("_site/"):]
        for source in words[1:-1]:
            copies[dest + Path(source).name if dest.endswith("/") else dest] = source
    return copies


def published_file(base: Path, rel: str) -> bool:
    """True when the URL path `rel` names a file under `base`, each part spelled exactly as on disk.

    `rel` is split on "/" the way a web server splits it, not parsed as a local path:
    pathlib drops a trailing slash and splits on backslashes on Windows, and Windows
    matches names case-insensitively, while Pages serves from a case-sensitive Linux
    file system where `favicon-32.png/` and `FAVICON-32.PNG` both 404. Every part must
    equal a directory entry's name, which refuses an empty part (a trailing or doubled
    slash), `.` and `..`, and the last part must be a file.
    """
    path = base
    for part in rel.split("/"):
        # "", "." and ".." are never directory entries, so this also refuses them.
        if not path.is_dir() or part not in {child.name for child in path.iterdir()}:
            return False
        path = path / part
    return path.is_file()


def github_slug(heading: str) -> str:
    """GitHub's heading anchor: lowercase, drop punctuation, spaces to hyphens."""
    text = re.sub(r"`", "", heading.strip().lower())
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def heading_slugs(markdown: Path) -> set[str]:
    slugs: set[str] = set()
    in_fence = False
    for line in markdown.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            match = re.match(r"^#{1,6}\s+(.*?)\s*#*\s*$", line)
            if match:
                slugs.add(github_slug(match.group(1)))
    return slugs


def check_repo_link(href: str, root: Path) -> str | None:
    target, _, fragment = href.partition("#")
    target = target.rstrip("/")
    if target == REPO_URL:
        if fragment in ("", "readme"):
            return None
        path = root / "README.md"
    elif target.startswith(BLOB_PREFIX):
        path = root / target[len(BLOB_PREFIX):]
    else:
        return None
    if not path.exists():
        return f"{href}: {path.relative_to(root).as_posix()} does not exist"
    if fragment and path.suffix == ".md" and fragment not in heading_slugs(path):
        return f"{href}: no heading with anchor #{fragment} in {path.relative_to(root).as_posix()}"
    return None


def check(root: Path) -> list[str]:
    """Every page in site/; a page other than index.html names itself at the end of each error."""
    site = root / "site"
    copies = deploy_copies((root / PAGES_WORKFLOW).read_text(encoding="utf-8"))
    pages: dict[str, _Links] = {}
    for page in sorted(site.glob("*.html")):
        pages[page.name] = _Links()
        pages[page.name].feed(landing_page(root) if page.name == "index.html" else page.read_text(encoding="utf-8").replace("<wbr>", ""))
    errors: list[str] = []
    for name, links in pages.items():
        where = "" if name == "index.html" else f" ({name})"
        errors += [error + where for error in _check_page(links, root, copies, pages)]
    return errors


def _check_page(links: _Links, root: Path, copies: dict[str, str], pages: dict[str, _Links]) -> list[str]:
    errors: list[str] = []
    for href in links.refs:
        if href.startswith("#"):
            if href[1:] not in links.ids:
                errors.append(f"{href}: no element with that id on the page")
        elif href.startswith(REPO_URL):
            error = check_repo_link(href, root)
            if error:
                errors.append(error)
        elif not re.match(r"^[a-z]+:", href):
            path, hash_mark, target_id = href.partition("#")
            if not (published_file(root / "site", path) or (path in copies and published_file(root, copies[path]))):
                errors.append(f"{href}: not in site/, and no pages.yml cp line copies an existing file there")
            elif hash_mark and (path not in pages or target_id not in pages[path].ids):
                errors.append(f"{href}: no element with that id in {path}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Check that every link on the Pages site resolves.")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args()
    errors = check(args.root)
    for error in errors:
        print(f"FAIL: {error}")
    if errors:
        return 1
    print("PASS: every site link resolves, anchors included")
    return 0


if __name__ == "__main__":
    sys.exit(main())
