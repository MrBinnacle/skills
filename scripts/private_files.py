"""Mark a test case that reads a file this repository does not publish.

The maintainer's workflow, hook configuration, brand files and agent instructions are kept
out of git (#630). A suite that opened one crashed in a clean clone, and the crash also hid
every public check after it (measured 2026-12-15: 21 suites).

    @needs("AGENTS-REFERENCE.md")
    def case_release_step_names_the_listing() -> None: ...

With the file present the case runs. With it absent the case prints SKIP and the suite ends
with a PARTIAL line, so a partial run never reads as a full one. `ci_local.py`, the gate
before every merge, sets REQUIRE_PRIVATE_FILES=1: there the case runs and fails.
"""
from __future__ import annotations

import atexit
import functools
import os
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
SKIPPED: list[str] = []


def needs(*names: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    missing = [name for name in names if not (ROOT / name).exists()]

    def mark(case: Callable[..., Any]) -> Callable[..., Any]:
        if not missing or os.environ.get("REQUIRE_PRIVATE_FILES") == "1":
            return case

        @functools.wraps(case)
        def skip(*_args: Any, **_kwargs: Any) -> None:
            SKIPPED.append(case.__name__)
            print(f"SKIP {case.__name__}: needs {', '.join(missing)}, which is not published")

        return skip

    return mark


@atexit.register
def _report() -> None:
    if SKIPPED:
        print(f"PARTIAL: {len(SKIPPED)} case(s) skipped for unpublished files. This is not a full pass.")
