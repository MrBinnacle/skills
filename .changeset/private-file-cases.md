---
"mrbinnacle-skills": patch
---

The script suites now run in a clean clone. Twenty-one of them opened a file this repository does not publish, such as the maintainer's workflow or brand files, and stopped there, which also hid the checks that came after. Each such case now names its file through `scripts/private_files.py`. Without the file the case prints `SKIP`, the other cases run, and the suite ends with a `PARTIAL` line that counts what it skipped. `scripts/ci_local.py`, which the maintainer runs before a merge, sets `REQUIRE_PRIVATE_FILES=1`, so there a missing file is a failure.
